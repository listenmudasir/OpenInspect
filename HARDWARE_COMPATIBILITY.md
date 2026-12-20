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
