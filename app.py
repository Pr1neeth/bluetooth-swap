import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from time import monotonic

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision
from PIL import Image, ImageTk

from head_gestures import HOLD_SECONDS, TURN_DEGREES, HeadGestures, yaw_from_matrix
from windows_media import pause_laptop_media, resume_laptop_media


MODEL_PATH = Path(__file__).resolve().parent / "models" / "face_landmarker.task"
BACKGROUND = "#111820"
PANEL = "#1a2530"
PREVIEW = "#080e15"
TEXT = "#eef5fc"
MUTED = "#b3c1ce"
ACCENT = "#8ce1ce"

STATUS = {
    "calibrating": "Look straight ahead and hold still.",
    "face_missing": "Face out of view. Face the camera to continue.",
    "ready": "Tracking head position.",
    "holding": "Hold your head here.",
}


def open_camera(index):
    for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF):
        camera = cv2.VideoCapture(index, backend)
        if camera.isOpened():
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            ok, _ = camera.read()
            if ok:
                return camera
        camera.release()
    raise RuntimeError(
        f"Camera {index} is unavailable. Close other camera apps and check Windows camera access."
    )


class HeadTrackingApp:
    def __init__(self, root, camera_index):
        self.root = root
        self.camera_index = camera_index
        self.media_executor = ThreadPoolExecutor(max_workers=1)
        self.media_job = None
        self.media_callback = None
        self.media_target = None
        self.paused_sessions = ()
        self.gestures = HeadGestures()
        self.camera = None
        self.landmarker = None
        self.frame_callback = None
        self.last_frame_at = None
        self.preview_image = None

        root.title("Bluetooth Swap · Head Tracking")
        root.geometry("960x610")
        root.minsize(760, 500)
        root.configure(bg=BACKGROUND)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda _: self.stop_camera())
        root.bind("<KeyPress-r>", lambda _: self.calibrate())
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        header = tk.Frame(root, bg=BACKGROUND)
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 14))
        self.label(header, "Bluetooth Swap", size=25, bold=True).pack(anchor="w")
        self.label(header, "Pause and resume laptop media", color=MUTED).pack(anchor="w")

        body = tk.Frame(root, bg=BACKGROUND)
        body.grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 22))
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        camera_panel = tk.Frame(body, bg=PANEL)
        camera_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        self.label(camera_panel, "Camera preview", bg=PANEL, bold=True).pack(anchor="w", padx=14, pady=10)
        self.preview = tk.Canvas(camera_panel, bg=PREVIEW, highlightthickness=0, width=420, height=300)
        self.preview.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.preview_placeholder = self.preview.create_text(
            0, 0, text="Camera is off", fill=MUTED, font=("Segoe UI", 13)
        )
        self.preview_item = self.preview.create_image(0, 0)
        self.preview.bind("<Configure>", self.position_preview)

        controls = tk.Frame(body, bg=PANEL, padx=16, pady=12)
        controls.grid(row=0, column=1, sticky="ns")
        buttons = tk.Frame(controls, bg=PANEL)
        buttons.pack(fill="x", pady=(0, 14))
        self.camera_button = ttk.Button(buttons, text="Start camera", command=self.start_camera)
        self.camera_button.pack(side="left", padx=(0, 8))
        self.calibrate_button = ttk.Button(buttons, text="Recalibrate", command=self.calibrate, state="disabled")
        self.calibrate_button.pack(side="left")

        self.label(controls, "Tracking", bg=PANEL, bold=True).pack(anchor="w")
        self.status = self.label(controls, "Start the camera to calibrate.", bg=PANEL, color=MUTED, wrap=226)
        self.status.pack(anchor="w", fill="x", pady=(3, 10))
        self.angle = self.label(controls, "Yaw  —", bg=PANEL, color=ACCENT, size=16)
        self.angle.pack(anchor="w", pady=(0, 4))
        self.progress = ttk.Progressbar(controls, orient="horizontal", length=226, maximum=1)
        self.progress.pack(fill="x", pady=(0, 18))

        self.label(controls, "Looking toward", bg=PANEL, bold=True).pack(anchor="w")
        self.device = self.label(controls, "—", bg=PANEL, color=ACCENT, size=22, bold=True)
        self.device.pack(anchor="w", pady=(1, 9))
        self.label(controls, "Straight ahead → Resume", bg=PANEL).pack(anchor="w")
        self.label(controls, f"Either side ({TURN_DEGREES}°) → Pause", bg=PANEL).pack(anchor="w")
        self.label(
            controls, f"Hold for ~{HOLD_SECONDS * 1000:.0f} ms.",
            bg=PANEL, color=MUTED,
        ).pack(anchor="w", pady=(8, 12))
        self.label(controls, "Laptop playback", bg=PANEL, bold=True).pack(anchor="w")
        self.media_status = self.label(
            controls, "Waiting for calibration.", bg=PANEL, color=MUTED, wrap=226
        )
        self.media_status.pack(anchor="w", pady=(2, 6))

    @staticmethod
    def label(parent, text, bg=BACKGROUND, color=TEXT, size=11, bold=False, wrap=0):
        return tk.Label(
            parent, text=text, bg=bg, fg=color, wraplength=wrap, justify="left",
            font=("Segoe UI", size, "bold" if bold else "normal"),
        )

    def position_preview(self, event):
        for item in (self.preview_item, self.preview_placeholder):
            self.preview.coords(item, event.width // 2, event.height // 2)

    def start_camera(self):
        if self.camera is not None:
            return
        try:
            options = vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_buffer=MODEL_PATH.read_bytes()),
                running_mode=vision.RunningMode.VIDEO,
                output_facial_transformation_matrixes=True,
            )
            self.landmarker = vision.FaceLandmarker.create_from_options(options)
            self.camera = open_camera(self.camera_index)
        except FileNotFoundError:
            self.stop_camera("Model missing. Run setup.cmd and try again.")
            return
        except (OSError, RuntimeError, ValueError, cv2.error) as error:
            self.stop_camera(str(error))
            return

        self.camera_button.configure(text="Stop camera", command=self.stop_camera)
        self.calibrate_button.configure(state="normal")
        self.last_frame_at = monotonic()
        self.calibrate()
        self.read_frame()

    def calibrate(self):
        if self.camera is None:
            return
        self.gestures = HeadGestures()
        if self.media_job is None:
            self.media_status.configure(text="Waiting for calibration.")
        self.show_tracking()

    def select_device(self, device):
        self.device.configure(text=device)
        self.media_target = device
        if self.media_job is None:
            self.start_media_action(device)

    def start_media_action(self, device):
        if device == "Phone":
            self.media_status.configure(text="Pausing media…")
            self.media_job = self.media_executor.submit(pause_laptop_media)
        elif self.paused_sessions:
            self.media_status.configure(text="Resuming media…")
            self.media_job = self.media_executor.submit(resume_laptop_media, self.paused_sessions)
        else:
            self.media_status.configure(text="Ready to pause laptop media.")
            return
        self.media_callback = self.root.after(100, self.check_media_action, device)

    def check_media_action(self, device):
        if not self.media_job.done():
            self.media_callback = self.root.after(100, self.check_media_action, device)
            return
        try:
            result, failed = self.media_job.result()
        except (OSError, RuntimeError):
            message = "Windows media controls are unavailable."
        else:
            if device == "Phone":
                self.paused_sessions = result
                changed = len(result)
                verb = "pause"
                empty = "No playing media reported by Windows."
            else:
                self.paused_sessions = ()
                changed = result
                verb = "resume"
                empty = "Playback is already resumed or the player has closed."
            if changed:
                unit = "session" if changed == 1 else "sessions"
                message = f"{verb.capitalize()}d {changed} media {unit}."
                if failed:
                    message += f" Could not {verb} {failed}."
            elif failed:
                message = f"Windows could not {verb} the media."
            else:
                message = empty
        self.media_job = None
        self.media_callback = None
        self.media_status.configure(text=message)
        if self.camera is not None and self.media_target != device:
            self.start_media_action(self.media_target)

    def stop_camera(self, message="Camera stopped."):
        if self.frame_callback is not None:
            self.root.after_cancel(self.frame_callback)
            self.frame_callback = None
        if self.camera is not None:
            self.camera.release()
            self.camera = None
        if self.landmarker is not None:
            self.landmarker.close()
            self.landmarker = None
        self.preview.itemconfigure(self.preview_item, image="")
        self.preview_image = None
        self.preview.itemconfigure(self.preview_placeholder, state="normal")
        self.camera_button.configure(text="Start camera", command=self.start_camera)
        self.calibrate_button.configure(state="disabled")
        self.status.configure(text=message)
        self.angle.configure(text="Yaw  —")
        self.progress.configure(value=0)

    def read_frame(self):
        self.frame_callback = None
        try:
            ok, frame = self.camera.read()
            now = monotonic()
            if ok:
                self.last_frame_at = now
                self.process_frame(frame, now)
            else:
                self.gestures.update(None, now)
                self.show_tracking()
                if now - self.last_frame_at > 1:
                    self.stop_camera("Camera feed stopped. Reopen the camera to try again.")
                    return
        except (RuntimeError, ValueError, cv2.error) as error:
            self.stop_camera(str(error))
            return
        self.frame_callback = self.root.after(10, self.read_frame)

    def process_frame(self, frame, now):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self.landmarker.detect_for_video(image, int(now * 1000))
        matrices = result.facial_transformation_matrixes
        yaw = yaw_from_matrix(matrices[0]) if len(matrices) else None
        device = self.gestures.update(yaw, now)
        if device:
            self.select_device(device)
        self.show_tracking()

        if len(result.face_landmarks):
            height, width = rgb.shape[:2]
            for index in (1, 33, 263):
                point = result.face_landmarks[0][index]
                center = (round(point.x * width), round(point.y * height))
                cv2.circle(rgb, center, 4, (140, 225, 206), -1, cv2.LINE_AA)
        picture = Image.fromarray(cv2.flip(rgb, 1))
        picture.thumbnail((self.preview.winfo_width(), self.preview.winfo_height()))
        self.preview_image = ImageTk.PhotoImage(picture)
        self.preview.itemconfigure(self.preview_item, image=self.preview_image)
        self.preview.itemconfigure(self.preview_placeholder, state="hidden")

    def show_tracking(self):
        self.status.configure(text=STATUS[self.gestures.state])
        yaw = self.gestures.yaw
        self.angle.configure(text="Yaw  —" if yaw is None else f"Yaw  {yaw:+.0f}°")
        self.progress.configure(value=self.gestures.progress)

    def close(self):
        self.stop_camera()
        if self.media_callback is not None:
            self.root.after_cancel(self.media_callback)
        self.media_executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def show_launcher(root, camera_index):
    root.title("Bluetooth Swap Launcher")
    root.attributes("-toolwindow", True)
    root.resizable(False, False)

    def launch_tracking():
        root.withdraw()
        window = tk.Toplevel(root)
        app = HeadTrackingApp(window, camera_index)

        def return_to_launcher():
            app.close()
            root.deiconify()

        window.protocol("WM_DELETE_WINDOW", return_to_launcher)
        window.after(100, app.start_camera)

    frame = ttk.Frame(root, padding=12)
    frame.pack()
    ttk.Button(frame, text="Start camera", command=launch_tracking, width=20).pack()
    root.update_idletasks()
    x = root.winfo_screenwidth() - root.winfo_reqwidth() - 28
    y = root.winfo_screenheight() - root.winfo_reqheight() - 98
    root.geometry(f"+{max(0, x)}+{max(0, y)}")


def main():
    parser = argparse.ArgumentParser(description="Laptop camera head-turn prototype.")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index (default 0)")
    launch = parser.add_mutually_exclusive_group()
    launch.add_argument("--start-camera", action="store_true", help="Start tracking when the window opens")
    launch.add_argument("--widget", action="store_true", help="Show a small Start camera launcher")
    args = parser.parse_args()
    root = tk.Tk()
    if args.widget:
        show_launcher(root, args.camera)
    else:
        app = HeadTrackingApp(root, args.camera)
        if args.start_camera:
            root.after(100, app.start_camera)
    root.mainloop()


if __name__ == "__main__":
    main()
