"""Hardware-neutral industrial camera acquisition adapters.

This module intentionally does not depend on vendor SDKs unless their optional
package is installed. Acquisition failures are reported as explicit frame
errors; adapters never fabricate an inspection result.
"""

from __future__ import annotations

from dataclasses import dataclass
import importlib
from importlib import metadata
import os
import re
import time
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

FORMATS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}


@dataclass(frozen=True)
class CameraInfo:
    adapter: str
    identifier: str
    name: str
    vendor: str = ""
    serial: str = ""


@dataclass(frozen=True)
class Frame:
    image: np.ndarray
    frame_id: str
    timestamp_ns: int
    camera: str
    metadata: dict


class CameraError(RuntimeError):
    pass


class EndOfStream(CameraError):
    pass


class Camera:
    adapter = "base"

    def open(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass

    def grab(self) -> Frame:
        raise NotImplementedError

    def configure(self, settings: dict) -> None:
        for name, value in settings.items():
            setattr(self, name, value)

    def reconnect(self) -> None:
        self.close()
        self.open()


class UVCCamera(Camera):
    adapter = "uvc"

    def __init__(self, identifier: str = "0", settings: dict | None = None):
        self.identifier = str(identifier)
        self.capture = None
        self._frame = 0
        self._settings = settings or {}

    def open(self) -> None:
        index = int(self.identifier) if self.identifier.isdigit() else self.identifier
        self.capture = cv2.VideoCapture(index)
        if not self.capture.isOpened():
            raise CameraError("Cannot open video capture")
        self.configure(self._settings)

    def configure(self, settings: dict) -> None:
        if self.capture is None:
            self._settings = dict(settings)
            return
        names = {
            "exposure": cv2.CAP_PROP_EXPOSURE,
            "gain": cv2.CAP_PROP_GAIN,
            "fps": cv2.CAP_PROP_FPS,
            "width": cv2.CAP_PROP_FRAME_WIDTH,
            "height": cv2.CAP_PROP_FRAME_HEIGHT,
            "brightness": cv2.CAP_PROP_BRIGHTNESS,
            "contrast": cv2.CAP_PROP_CONTRAST,
        }
        for name, value in settings.items():
            if name not in names:
                raise CameraError(f"Unsupported UVC camera setting: {name}")
            if not self.capture.set(names[name], float(value)):
                raise CameraError(f"UVC camera rejected setting: {name}")

    def grab(self) -> Frame:
        if self.capture is None:
            raise CameraError("Camera is not open")
        ok, image = self.capture.read()
        if not ok or image is None:
            raise CameraError("Video capture failed")
        if image.ndim == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        self._frame += 1
        stamp = time.monotonic_ns()
        return Frame(
            image=np.ascontiguousarray(image),
            frame_id=f"{self.identifier}:{self._frame}",
            timestamp_ns=stamp,
            camera=self.identifier,
            metadata={"adapter": self.adapter, "timestamp_source": "host"},
        )

    def close(self) -> None:
        if self.capture is not None:
            self.capture.release()
            self.capture = None


class DirectoryCamera(Camera):
    adapter = "directory"

    def __init__(self, identifier: str, fps: float = 1.0, loop: bool = False):
        self.path = Path(identifier)
        self.fps = fps
        self.loop = loop
        self._paths: list[Path] = []
        self._index = 0
        self._frame = 0

    def open(self) -> None:
        if not self.path.is_dir():
            raise CameraError(f"Directory does not exist: {self.path}")
        self._paths = sorted(
            p
            for p in self.path.iterdir()
            if p.is_file() and p.suffix.lower() in FORMATS
        )
        if not self._paths:
            raise CameraError(f"No supported images in {self.path}")
        self._index = 0

    def grab(self) -> Frame:
        if not self._paths:
            raise CameraError("Camera is not open")
        if self._index >= len(self._paths):
            if not self.loop:
                raise EndOfStream("End of directory stream")
            self._index = 0
        path = self._paths[self._index]
        self._index += 1
        image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if image is None:
            raise CameraError(f"Cannot decode capture: {path}")
        if image.ndim == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        self._frame += 1
        time.sleep(1.0 / self.fps)
        return Frame(
            np.ascontiguousarray(image),
            f"{self._frame}",
            time.monotonic_ns(),
            str(self.path),
            {"adapter": self.adapter, "source_path": str(path)},
        )


class SimulatedCamera(Camera):
    adapter = "simulated"

    def __init__(
        self,
        identifier: str = "simulation",
        width: int = 320,
        height: int = 240,
        fps: float = 10.0,
        defects: Iterable[int] = (),
    ):
        self.identifier = identifier or "simulated"
        self.width = width
        self.height = height
        self.fps = fps
        self.defects = set(defects)
        self._frame = 0
        self._open = False

    def open(self) -> None:
        self._open = True

    def grab(self) -> Frame:
        if not self._open:
            raise CameraError("Camera is not open")
        x = np.arange(self.width, dtype=np.uint16)
        y = np.arange(self.height, dtype=np.uint16)
        image = np.uint8(140 + ((x[None, :] + y[:, None] * 2) % 45))
        if self._frame in self.defects:
            image[70:95, 120:155] = 25
        self._frame += 1
        time.sleep(1.0 / self.fps)
        return Frame(
            image,
            f"{self.identifier}:{self._frame}",
            time.monotonic_ns(),
            self.identifier,
            {"adapter": self.adapter, "simulated": True},
        )

    def close(self) -> None:
        self._open = False


class PylonCamera(Camera):
    adapter = "basler"

    def __init__(self, identifier: str = "", settings: dict | None = None):
        self.identifier = identifier
        self._settings = settings or {}
        self._camera = None
        self._frame = 0

    def open(self) -> None:
        try:
            pylon = importlib.import_module("pypylon.pylon")
        except ImportError as exc:
            raise CameraError(
                "Install the Basler adapter with 'pip install pypylon'"
            ) from exc
        factory = pylon.TlFactory.GetInstance()
        devices = factory.EnumerateDevices()
        if not devices:
            raise CameraError("No Basler cameras discovered")
        if self.identifier:
            devices = [
                d
                for d in devices
                if self.identifier in (d.GetSerialNumber(), d.GetFullName())
            ]
            if not devices:
                raise CameraError(f"Basler camera not found: {self.identifier}")
        if len(devices) != 1:
            raise CameraError("Specify one unique Basler camera serial")
        self.identifier = devices[0].GetSerialNumber()
        self._camera = pylon.InstantCamera(factory.CreateDevice(devices[0]))
        aliases = {
            "exposure": "ExposureTime",
            "gain": "Gain",
            "width": "Width",
            "height": "Height",
            "trigger_mode": "TriggerMode",
            "trigger_source": "TriggerSource",
            "pixel_format": "PixelFormat",
        }
        try:
            self._camera.Open()
            for name, value in self._settings.items():
                getattr(self._camera, aliases.get(name, name)).SetValue(value)
            self._camera.StartGrabbing()
        except Exception as exc:
            self.close()
            raise CameraError(f"Basler setup failed: {exc}") from exc

    def grab(self) -> Frame:
        if self._camera is None:
            raise CameraError("Camera is not open")
        try:
            grab = self._camera.RetrieveResult(5000)
            if grab is None:
                raise CameraError("Basler capture timed out")
            try:
                if not grab.GrabSucceeded():
                    raise CameraError(
                        f"Basler frame failed: {grab.GetErrorDescription()}"
                    )
                fmt = str(self._camera.PixelFormat.GetValue())
                image = genicam_to_gray(grab.Array, fmt).copy()
                block = grab.GetBlockID()
            finally:
                grab.Release()
        except Exception as exc:
            raise CameraError(f"Basler acquisition failed: {exc}") from exc
        return Frame(
            image,
            f"{self.identifier}:{block}",
            time.monotonic_ns(),
            self.identifier,
            {
                "adapter": self.adapter,
                "pixel_format": fmt,
                "timestamp_source": "host_monotonic",
            },
        )

    def close(self) -> None:
        if self._camera is not None:
            camera, self._camera = self._camera, None
            try:
                if camera.IsGrabbing():
                    camera.StopGrabbing()
            finally:
                camera.Close()


class GenICamCamera(Camera):
    adapter = "genicam"

    def __init__(self, identifier: str = "", settings: dict | None = None):
        self.identifier = identifier
        self._settings = settings or {}
        self._harvester = None
        self._camera = None
        self._started = False
        self._frame = 0

    def open(self) -> None:
        try:
            from harvesters.core import Harvester
        except ImportError as exc:
            raise CameraError(
                "Install GenICam support with 'pip install harvesters'"
            ) from exc
        h = Harvester()
        try:
            cti_files = self._settings.get("cti_files")
            if cti_files is None:
                cti_files = os.environ.get("GENICAM_GENTL64_PATH", "")
                cti_files = cti_files.split(os.pathsep) if cti_files else []
            if isinstance(cti_files, str):
                cti_files = [cti_files]
            if not cti_files:
                raise CameraError(
                    "GenICam requires a vendor GenTL producer (.cti); "
                    "set GENICAM_GENTL64_PATH or provide cti_files"
                )
            producers = []
            for entry in cti_files:
                path = Path(entry)
                if path.is_dir():
                    producers.extend(sorted(path.glob("*.cti")))
                elif path.is_file() and path.suffix.lower() == ".cti":
                    producers.append(path)
                else:
                    raise CameraError(f"GenTL producer not found: {entry}")
            if not producers:
                raise CameraError("No GenTL producer (.cti) found in configured paths")
            for producer in producers:
                h.add_file(str(producer))
            h.update()
        except CameraError:
            h.reset()
            raise
        except Exception as exc:
            h.reset()
            raise CameraError(f"Cannot load GenICam transport: {exc}") from exc
        devices = h.device_info_list
        if not devices:
            h.reset()
            raise CameraError("No GenICam cameras discovered")
        index = 0
        if self.identifier:
            matches = [
                i
                for i, d in enumerate(devices)
                if self.identifier
                in (str(getattr(d, k, "")) for k in ("serial_number", "model"))
            ]
            if len(matches) != 1:
                h.reset()
                raise CameraError(
                    f"Expected one matching GenICam camera: {self.identifier}"
                )
            index = matches[0]
        elif len(devices) != 1:
            h.reset()
            raise CameraError("Specify a unique GenICam serial")
        try:
            self._camera = h.create(index)
            self._harvester = h
            self.configure(self._settings)
            self._camera.start()
            self._started = True
        except Exception as exc:
            self.close()
            if isinstance(exc, CameraError):
                raise
            raise CameraError(f"Cannot initialize GenICam camera: {exc}") from exc

    def configure(self, settings: dict) -> None:
        if self._camera is None:
            self._settings = dict(settings)
            return
        aliases = {
            "exposure": "ExposureTime",
            "gain": "Gain",
            "width": "Width",
            "height": "Height",
            "fps": "AcquisitionFrameRate",
            "trigger_mode": "TriggerMode",
            "trigger_source": "TriggerSource",
            "pixel_format": "PixelFormat",
        }
        node_map = self._camera.remote_device.node_map
        for key, value in settings.items():
            if key == "cti_files":
                continue
            node_name = aliases.get(key, key)
            try:
                node = getattr(node_map, node_name)
                node.value = value
            except (AttributeError, TypeError, ValueError) as exc:
                raise CameraError(
                    f"Cannot configure GenICam feature {node_name}: {exc}"
                ) from exc

    def grab(self) -> Frame:
        if self._camera is None:
            raise CameraError("Camera is not open")
        try:
            with self._camera.fetch(timeout=5.0) as buffer:
                component = buffer.payload.components[0]
                # Own the image before the transport can recycle this buffer.
                image = np.array(component.data, copy=True)
                pixel_format = str(component.data_format)
                frame_id = getattr(buffer, "frame_id", None)
                if image.ndim == 1:
                    channels = 3 if pixel_format in ("RGB8", "BGR8") else 1
                    shape = (component.height, component.width)
                    image = image.reshape((*shape, 3) if channels == 3 else shape)
        except Exception as exc:
            raise CameraError(f"GenICam frame failed: {exc}") from exc
        image = genicam_to_gray(image, pixel_format)
        self._frame += 1
        return Frame(
            np.ascontiguousarray(image),
            str(frame_id if frame_id is not None else self._frame),
            time.monotonic_ns(),
            self.identifier or "genicam",
            {
                "adapter": self.adapter,
                "pixel_format": pixel_format,
                "timestamp_source": "host_monotonic",
            },
        )

    def close(self) -> None:
        if self._camera is not None:
            if self._started:
                self._camera.stop()
                self._started = False
            self._camera.destroy()
            self._camera = None
        if self._harvester is not None:
            self._harvester.reset()
            self._harvester = None


def genicam_to_gray(image: np.ndarray, pixel_format: str) -> np.ndarray:
    if pixel_format in ("RGB8", "BGR8"):
        if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
            raise CameraError("Invalid RGB or BGR frame layout")
        return cv2.cvtColor(
            image, cv2.COLOR_RGB2GRAY if pixel_format == "RGB8" else cv2.COLOR_BGR2GRAY
        )
    layout = re.fullmatch(r"(Mono|Bayer(RG|GR|GB|BG))(8|10|12|14|16)", pixel_format)
    if not layout or image.ndim != 2:
        raise CameraError(f"Unsupported camera format or layout: {pixel_format}")
    depth = int(layout[3])
    if (
        image.dtype != (np.uint8 if depth == 8 else np.uint16)
        or image.max() >= 2**depth
    ):
        raise CameraError(f"Invalid bit depth for {pixel_format}")
    if layout[2]:
        codes = {
            "RG": cv2.COLOR_BayerRGGB2GRAY,
            "GR": cv2.COLOR_BayerGRBG2GRAY,
            "GB": cv2.COLOR_BayerGBRG2GRAY,
            "BG": cv2.COLOR_BayerBGGR2GRAY,
        }
        image = cv2.cvtColor(image, codes[layout[2]])
    if image.dtype != np.uint8:
        scale = 255.0 / ((1 << depth) - 1)
        image = np.clip(np.rint(image.astype(np.float32) * scale), 0, 255).astype(
            np.uint8
        )
    if image.ndim != 2:
        raise CameraError(f"Expected single-channel image, got shape {image.shape}")
    return np.ascontiguousarray(image)


class CameraSession:
    """Reopen a camera after transport failures with bounded retries."""

    def __init__(self, factory, max_retries: int = 3, reconnect_delay: float = 0.25):
        if max_retries < 1:
            raise ValueError("max_retries must be at least 1")
        self.factory = factory
        self.max_retries = max_retries
        self.reconnect_delay = reconnect_delay
        last_error = None
        self.camera = None
        for attempt in range(max_retries):
            candidate = factory()
            try:
                candidate.open()
                self.camera = candidate
                break
            except (CameraError, OSError, cv2.error) as exc:
                last_error = exc
                candidate.close()
                if attempt + 1 < max_retries:
                    time.sleep(reconnect_delay)
        if self.camera is None:
            raise CameraError(
                f"Camera could not open after {max_retries} attempts: {last_error}"
            )
        self.failures = 0

    def grab(self) -> Frame:
        last_error = None
        for attempt in range(self.max_retries):
            try:
                frame = self.camera.grab()
                self.failures = 0
                return frame
            except EndOfStream:
                raise
            except (CameraError, OSError, cv2.error) as exc:
                last_error = exc
                self.failures += 1
                if attempt + 1 >= self.max_retries:
                    break
                time.sleep(self.reconnect_delay)
                try:
                    self.camera.reconnect()
                except (CameraError, OSError, cv2.error) as exc:
                    last_error = exc
        raise CameraError(
            f"Camera unavailable after {self.max_retries} attempts: {last_error}"
        )

    def close(self) -> None:
        self.camera.close()


ADAPTERS = {
    "uvc": UVCCamera,
    "opencv": UVCCamera,
    "rtsp": UVCCamera,
    "ip": UVCCamera,
    "network": UVCCamera,
    "directory": DirectoryCamera,
    "simulated": SimulatedCamera,
    "basler": PylonCamera,
    "pylon": PylonCamera,
    "genicam": GenICamCamera,
}


def load_adapter_plugins() -> None:
    """Register third-party SDK adapters through the
    ``openinspect.camera_adapters`` entry-point group.
    """
    try:
        entries = metadata.entry_points(group="openinspect.camera_adapters")
    except TypeError:
        entries = metadata.entry_points().get("openinspect.camera_adapters", ())
    for entry in entries:
        try:
            factory = entry.load()
            if callable(factory):
                factory(ADAPTERS)
        except Exception as exc:
            raise CameraError(
                f"Cannot load camera adapter {entry.name}: {exc}"
            ) from exc


def create_camera(
    adapter: str, identifier: str = "", settings: dict | None = None, **kwargs
) -> Camera:
    load_adapter_plugins()
    name = adapter.lower().strip()
    if name not in ADAPTERS:
        raise CameraError(
            f"Unknown camera adapter '{adapter}'. Available: {', '.join(sorted(ADAPTERS))}"
        )
    cls = ADAPTERS[name]
    if name == "directory":
        camera = cls(identifier, **kwargs)
    elif name == "simulated":
        camera = cls(
            identifier or "simulated",
            width=(settings or {}).get("width", 320),
            height=(settings or {}).get("height", 240),
            fps=kwargs.get("fps", (settings or {}).get("fps", 10.0)),
            defects=(settings or {}).get("defects", ()),
        )
    elif name in ("uvc", "opencv", "rtsp", "ip", "network"):
        camera = cls(identifier or "0", settings)
    else:
        camera = cls(identifier, settings)
    return camera


def open_camera(
    adapter: str, identifier: str = "", settings: dict | None = None, **kwargs
) -> Camera:
    camera = create_camera(adapter, identifier, settings, **kwargs)
    camera.open()
    return camera


def discover() -> list[CameraInfo]:
    found = []
    if hasattr(cv2, "setLogLevel"):
        cv2.setLogLevel(0)
    if hasattr(cv2, "utils") and hasattr(cv2.utils, "logging"):
        logging = cv2.utils.logging
        logging.setLogLevel(getattr(logging, "LOG_LEVEL_SILENT", 0))
    for index in range(4):
        capture = cv2.VideoCapture(index)
        if capture.isOpened():
            found.append(CameraInfo("uvc", str(index), f"UVC camera {index}"))
            capture.release()
    try:
        pylon = importlib.import_module("pypylon.pylon")
        factory = pylon.TlFactory.GetInstance()
        for device in factory.EnumerateDevices():
            info = device
            found.append(
                CameraInfo(
                    "basler",
                    info.GetSerialNumber(),
                    info.GetModelName(),
                    vendor="Basler",
                    serial=info.GetSerialNumber(),
                )
            )
    except (ImportError, AttributeError):
        pass
    return found
