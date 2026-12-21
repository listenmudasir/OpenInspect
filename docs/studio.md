# Inspect a fixed view in the browser

[Open Studio](https://listenmudasir.github.io/OpenInspect/) · [100-board failure analysis](../benchmarks/studio-pcb1/README.md) · [Detection code](studio/engine.js)

Studio compares a capture with a single known-good reference. It is useful for investigating changes inside a repeatable view, such as the leads on a PCB. **Do not use it for line control or part release.** It cannot qualify a detector or replace a calibrated measurement instrument.

## Try two annotated cases

1. Open **013.JPG** and select region **#1** to zoom to a bent lead. Switch between **Capture**, **Reference**, **Response** and **Ground truth**. The cyan rectangle is the region of interest (ROI). Orange pixels are thresholded changes and pink pixels are the independent VisA annotation. Untick **Overlays** to remove the boxes.
2. Select **Fit**, then open **075.JPG**. The board is labeled defective. The selected lead region misses the defect. Switch to **Ground truth** to see where the annotation lies. A local CLEAR cannot establish a good board.
3. Draw a new ROI, select **Run inspection**, then **Inspect all**. All earlier results are invalidated when the settings change. A new selection after batch completion reprocesses the selected image to display its full-resolution layers.

The eight examples are deliberately selected development images. Their labels are visible for teaching. Mask pixels are consulted only after scoring. The original images and annotations come from [VisA](https://registry.opendata.aws/visa/) by Zou et al. under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [source paths and hashes](studio/samples/manifest.json) and [credits](../NOTICE.md).

## Use your own captures

Open the hosted HTTPS page, or serve a trusted checkout locally with Python 3.

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory docs
```

Visit [localhost](http://127.0.0.1:8080/). The app requires a secure context or localhost for Web Crypto and a server for the worker and assets. Images selected from disk are processed in browser memory. The app has no upload endpoint, analytics or third-party scripts. Use a local checkout on an isolated workstation for confidential images. Close the page to end the session.

1. **Import images** accepts one good reference and 1–50 uniquely named, opaque JPEG or PNG captures. Use matching dimensions, at least 96 pixels per side, at most 8 MP and adequate RAM. The browser decodes images into 8-bit RGBA. Use fixed lighting, matched focus, a rigid mount and stable magnification. Check the reference independently.
2. **Draw ROI** and drag across the region to inspect. Drag normally to pan. Scroll or use + and − to zoom. Numeric bounds are under **Region**. All coordinates are in reference pixels, with the upper left at (0, 0). The default for imported images leaves a 12% margin on each side to allow alignment.
3. **Measure** a line between two points on a traceable reference. Enter the known distance in mm and press **Set scale**, or type pixels per mm. Check a second known length elsewhere in the field. Dimensions assume uniform scale and square pixels. Changed area is the number of accepted pixels divided by scale squared. A response region can cover only a fragment of a defect or include a shadow. Its box does not measure true defect geometry.
4. Set **Difference threshold** in grayscale levels, **Minimum area** in pixels and **Edge tolerance** in pixels. Keep 180° rotation disabled whenever reversed placement could be a defect. Choose limits on development captures and freeze them before independent evaluation.
5. **Run inspection** evaluates one capture. **Inspect all** processes the queue sequentially. Stop leaves unprocessed captures PENDING. ERROR, REVIEW, missing frames and pending records all require investigation. A skipped file cannot be detected without a separate roster.
6. **Save settings** downloads JSON. **Load settings** checks the engine ID, dimensions, reference file SHA-256 and limits before rerunning the selected image. The file identifies a configuration and provides no approval or digital signature. **Export results** offers JSON with settings, measurements, poses and file hashes, a CSV summary or a PNG of the current viewport. Keep these exports private.

## Algorithm and scope

The browser implements a deterministic grayscale baseline in a Web Worker. It runs independently from the [Python recipe comparison](methods.md) and [CAD assembly workflow](pcba.md). Its settings cannot be promoted to a station runner.

- Smooth both images with a 5 × 5 box filter. Search for translation up to approximately 9% per axis by sparse normalized correlation, then refine translation and in-plane rotation on denser samples. Optional half-turn search considers two coarse orientations. Accept residual rotation strictly below 4° and correlation at least 0.76. Weak, ambiguous, clipped and boundary cases return ERROR. These are heuristic checks. Repetitive texture and perspective changes can still produce a wrong pose.
- Inside the ROI, sample the registered capture at the nearest pixel. At each reference location, compute the lowest and highest smoothed intensity in a square neighborhood of radius *r*. The response is the distance outside this interval, or zero inside. This tolerates local edge displacement and can hide small changes.
- Retain pixels strictly exceeding the intensity threshold. Find 8-connected components and keep areas at least as large as the minimum. Any retained region gives REVIEW. More than 2,000 regions gives ERROR. The worker has a 30-second timeout after image decoding. Browser execution provides no real-time guarantee.
- For annotated captures, intersect the accepted pixel set with the aligned full-frame nonzero annotation. Mask IoU is the intersection divided by the union. A hit on a board can occur away from the true defect. IoU also penalizes labeled defects outside the ROI. No labels enter the detector.
- **Inspect** time starts before decoding and hashing the capture and includes optional mask decoding, worker startup and analysis. It excludes reference loading, overlay rendering, camera and control latency. It is not comparable with the Python runner's p95.

Only one rectangular ROI is active at a time. Color-only defects, texture changes, glare, out-of-plane deformation and faults outside the ROI need separate evaluation. The browser does not run learned inference, connect to a camera or drive a PLC.
