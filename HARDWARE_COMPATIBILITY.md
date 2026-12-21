# Hardware Compatibility

## Tested in software

- CPU execution through NumPy and OpenCV.
- 8-bit grayscale and convertible BGR captures.
- ONNX Runtime CPU, only when the optional dependency is available.
- Linux test environment.
- Simulated camera and file-directory acquisition adapters.
- UVC adapter registration; no attached hardware was available for acquisition testing.
- Basler and generic GenICam adapter entry points (require vendor packages); physical device behavior is untested.
- GenICam input supports explicit GenTL producer `.cti` files/directories and fixed bit-depth conversion for supported Mono/Bayer pixel formats; this is unit-tested but not validated against vendor transports.

The Basler and GenICam paths accept unpacked Mono and Bayer 8/10/12/14/16, plus RGB8 and BGR8 in the expected layout. Unsupported packing and inconsistent data types are rejected. Select a unique serial on multi-camera systems. Acquisition tests use software doubles for buffer lifetime and conversion behavior. See [capture reconciliation](docs/reconciliation.md).

## Not hardware-validated

- USB/UVC cameras.
- GigE Vision and USB3 Vision cameras.
- GenICam and Aravis integration.
- Basler or Hikrobot SDKs.
- Industrial PCs, Jetson, ARM or Windows services.
- Digital I/O, Modbus TCP or OPC UA.
- Physical triggers and rejection actuators.

## Compatibility policy

No camera or PLC compatibility claim is valid until acquisition, trigger-to-result timing and recovery behavior are tested on the target hardware. Unsupported devices must fail explicitly rather than route a previous result or CLEAR.

## Hardware camera support

[Run the five-frame reconciliation check](docs/reconciliation.md) before connecting equipment. It compares the entire station with an independent part roster and flags missing captures, conflicts, errors and repeated image bytes.

OpenInspect exposes hardware through a hardware-neutral camera adapter:

- UVC and OpenCV-compatible USB cameras.
- Network cameras and RTSP streams.
- Recorded image directories.
- Simulated cameras for integration tests.
- Basler cameras through the optional `pypylon` package.
- Generic GenICam devices through the optional `harvesters` package.
- Additional vendor SDKs through Python entry points in the
  `openinspect.camera_adapters` group.

Discover local UVC and Basler devices:

```sh
python -m pip install -e ".[cameras]"
openinspect-camera discover
```

Set up the local shadow station and run a simulated stream. Set image dimensions
to match the approved recipe; this sample uses the repository runner geometry.
It is a software smoke test, not an inspection-performance demonstration.

```sh
mkdir -p runs/captures
openinspect-monitor init runs/live.db --runner docs/runner.zip \
  --approved-by "Local test"
openinspect-camera run --db runs/live.db --root runs/captures \
  --adapter simulated --width 512 --height 308 --frames 100 \
  --fps 10 --line Press-A --lot LIVE
```

For GenICam, install the camera vendor's GenTL producer and supply its CTI path:

```sh
openinspect-camera run --db runs/live.db --root runs/captures \
  --adapter genicam --genicam-cti /path/to/vendor/producer.cti \
  --camera SERIAL_NUMBER --frames 100 --line Press-A --lot LIVE
```

Vendor SDK dependencies and physical cameras are not exercised by software
tests. This synchronous shadow runner does not provide hard cancellation of
blocked SDK calls, hardware triggering, or PLC outputs. Treat timing, trigger
synchronization and recovery as unvalidated until measured on the target
installation.
