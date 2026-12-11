# Bluetooth Swap

A Windows 11 prototype that pauses laptop media when you turn toward your phone and resumes it when you look straight ahead. Keep the headset connected to both devices through multipoint for audio handoff.

## Run it

The **Bluetooth Swap** Desktop shortcut opens the app and starts camera tracking. Look straight ahead to calibrate. For the small **Start camera** widget, run `& ".\Start Head Tracking.cmd" --widget` from the project folder in PowerShell. Closing the tracking window brings the widget back.

1. Open `Start Head Tracking.cmd`. Run `setup.cmd` on a fresh checkout or to install the new media control dependency. Setup uses Python 3.13 and internet access.
2. Click **Start camera** and look straight ahead until calibration finishes.
3. Turn about **25° to either side** for roughly **half a second** to pause playing laptop media.
4. Look straight ahead again for roughly **half a second** to resume the media that the app paused.

The prototype pauses playing sessions that expose a pause command through [Windows system media controls](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessionmanager). Games, calls, and other audio sources can still play if they lack a Windows media session. For multipoint on the WH-1000XM4, Sony documents how playback moves between sources in its [multipoint guide](https://helpguide.sony.net/mdr/wh1000xm4/v1/en/contents/TP0002935899.html).

Click **Recalibrate** or press **R** if you move the laptop or change position. Press **Esc** or click **Stop camera** to release the webcam.

The camera preview is mirrored. The yaw readout is relative to the calibrated pose. The app processes frames locally without saving or uploading them. With the dependencies and model installed, tracking runs offline. The pose estimator uses Google's [MediaPipe Face Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker?tab=Python).

If Windows picks a different webcam, use the camera index in PowerShell from the project folder. The default is `0`.

```powershell
.\.venv\Scripts\python.exe app.py --camera 1
```
