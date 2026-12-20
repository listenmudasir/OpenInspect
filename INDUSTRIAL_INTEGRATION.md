# Industrial Integration

OpenInspect currently provides no direct machine control.

## Existing interfaces

- Folder and JSONL file ingestion.
- SQLite shadow evidence.
- Independent image runner JSONL output.
- Named operator review fields.
- Hardware-neutral camera discovery and acquisition in `openinspect.camera`.
- `openinspect-camera discover` for detected UVC and optional Basler cameras.

## Required adapters

1. Camera acquisition abstraction.
2. Digital I/O and PLC handshake abstraction.
3. Trigger reconciliation and duplicate/stale frame handling.
4. Deadline and watchdog supervision.
5. Bounded result queue and durable evidence sink.

## Safety rule

No OpenInspect result may directly actuate a machine until a plant-approved, independently verified controller retains responsibility for part identity and safe rejection. Use physical line testing to verify timing and acknowledgement.
