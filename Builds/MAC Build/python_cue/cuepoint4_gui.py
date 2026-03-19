import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinterdnd2 import DND_FILES, TkinterDnD
import subprocess
import os
import csv
from datetime import datetime
import platform

# CONFIG
THRESHOLD = 45
MIN_SCENE_LEN = 300
SCENEDETECT_PATH = "scenedetect"

# Runtime storage
video_queue = []
stop_requested = False  # Global flag to handle stop signal

def extract_from_csv_file(csv_path, interval_seconds):
    cue_seconds = []
    current_target = interval_seconds

    with open(csv_path, newline='') as infile:
        reader = csv.reader(infile)
        rows = list(reader)

        if len(rows) < 3:
            return []

        header = rows[1]
        try:
            index = header.index("Start Time (seconds)")
        except ValueError:
            raise ValueError("Column 'Start Time (seconds)' not found.")

        data_rows = rows[2:]

        for row in data_rows:
            try:
                seconds = round(float(row[index]))
                if seconds >= current_target:
                    cue_seconds.append(str(seconds))
                    current_target += interval_seconds
            except:
                continue

    return cue_seconds

def add_file_to_queue(listbox):
    file_path = filedialog.askopenfilename(
        title="Select a video file",
        filetypes=[("Video Files", "*.mp4 *.mov *.mkv")]
    )
    if file_path:
        video_queue.append(file_path)
        listbox.insert(tk.END, os.path.basename(file_path))

def add_file_to_queue_from_path(file_path, listbox):
    if file_path and file_path.lower().endswith((".mp4", ".mov", ".mkv")):
        video_queue.append(file_path)
        listbox.insert(tk.END, os.path.basename(file_path))

def remove_selected_file(listbox):
    selection = listbox.curselection()
    if not selection:
        return
    index = selection[0]
    del video_queue[index]
    listbox.delete(index)

def stop_processing():
    global stop_requested
    stop_requested = True

def append_output_line(output_box, line):
    output_box.config(state="normal")
    output_box.insert(tk.END, line + "\n")
    output_box.see(tk.END)
    output_box.config(state="disabled")

def process_files(progress_label, progress_bar, interval_var, output_box):
    global stop_requested
    stop_requested = False
    btn.config(state="disabled")
    stop_btn.config(state="normal")

    if not video_queue:
        messagebox.showwarning("No Files", "Please add at least one video.")
        btn.config(state="normal")
        stop_btn.config(state="disabled")
        return

    try:
        interval_seconds = int(float(interval_var.get()) * 60)
    except:
        messagebox.showerror("Invalid Interval", "Select a valid interval.")
        btn.config(state="normal")
        stop_btn.config(state="disabled")
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if len(video_queue) == 1:
        base_name = os.path.splitext(os.path.basename(video_queue[0]))[0]
        output_filename = f"{base_name}_cuepoints_{timestamp}.txt"
    else:
        output_filename = f"moviebatchcuepoint_{timestamp}.txt"

    output_path = os.path.join(os.path.dirname(video_queue[0]), output_filename)
    result_lines = []

    for i, path in enumerate(video_queue, 1):
        filename = os.path.basename(path)
        progress_label.config(text=f"Processing {i}/{len(video_queue)}: {filename}")
        progress_bar["value"] = 0
        root.update()

        if stop_requested:
            result_lines.append(f"{filename} cue points: STOPPED BY USER")
            append_output_line(output_box, result_lines[-1])
            break

        output_dir = os.path.dirname(path)

        command = [
            SCENEDETECT_PATH,
            "-i", path,
            "-o", output_dir,
            "detect-content",
            "--threshold", str(THRESHOLD),
            "--min-scene-len", str(MIN_SCENE_LEN),
            "list-scenes"
        ]


        try:
            # Prevent terminal window from opening on Windows
            creationflags = 0
            if platform.system() == "Windows":
                creationflags = subprocess.CREATE_NO_WINDOW

            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                creationflags=creationflags  # 👈 suppress terminal
            )

            while True:
                line = process.stdout.readline()
                if not line:
                    break
                if "Progress:" in line:
                    try:
                        percent = int(line.split("Progress:")[1].split("%")[0].strip())
                        progress_bar["value"] = percent
                        root.update()
                    except:
                        pass

            process.wait()

            csv_found = None
            for f in os.listdir(output_dir):
                if f.endswith("-Scenes.csv") and os.path.splitext(filename)[0] in f:
                    csv_found = os.path.join(output_dir, f)
                    break

            if csv_found and os.path.isfile(csv_found):
                cue_points = extract_from_csv_file(csv_found, interval_seconds)
                if cue_points:
                    line = f"{filename} cue points: {', '.join(cue_points)}"
                    result_lines.append(line)
                else:
                    result_lines.append(f"{filename} cue points: (no valid cue found)")
            else:
                result_lines.append(f"{filename} cue points: ERROR - CSV not found")
        except Exception as e:
            result_lines.append(f"{filename} cue points: ERROR: {str(e)}")

        append_output_line(output_box, result_lines[-1])

    with open(output_path, "w") as out:
        for line in result_lines:
            out.write(line + "\n")

    progress_label.config(text=f"✅ Completed. Saved to: {output_filename}")
    progress_bar["value"] = 100
    btn.config(state="normal")
    stop_btn.config(state="disabled")
    messagebox.showinfo("Done", f"Output saved as:\n{output_filename}")

def copy_to_clipboard(output_box):
    full_text = output_box.get("1.0", tk.END).strip()
    only_numbers = []

    for line in full_text.splitlines():
        if "cue points:" in line and "ERROR" not in line and "no valid" not in line:
            parts = line.split("cue points:")
            if len(parts) == 2:
                numbers = parts[1].strip()
                only_numbers.append(numbers)

    result = "\n".join(only_numbers)
    root.clipboard_clear()
    root.clipboard_append(result)
    messagebox.showinfo("Copied", "Cue points copied to clipboard!")

# GUI
root = TkinterDnD.Tk()
root.title("Insurgence AI Cue Point Creator")
root.geometry("620x600")

interval_var = tk.StringVar(value="7.5")

status_label = tk.Label(root, text="Waiting...", font=("Arial", 12))
status_label.pack(pady=8)

# Add File Button + Listbox + Deselect Button
top_frame = tk.Frame(root)
top_frame.pack()

add_btn = tk.Button(top_frame, text="+ Add File", command=lambda: add_file_to_queue(file_listbox), font=("Arial", 11))
add_btn.pack(side="left", padx=5)

remove_btn = tk.Button(top_frame, text="– Deselect Movie", command=lambda: remove_selected_file(file_listbox), font=("Arial", 11))
remove_btn.pack(side="left", padx=5)

file_listbox = tk.Listbox(top_frame, width=40, height=4)
file_listbox.pack(side="left", padx=5)

# Drag and Drop Area
drop_label = tk.Label(root, text="📂 Drag video file here", font=("Arial", 11), relief="groove", borderwidth=2, width=50, height=2, bg="#f0f0f0")
drop_label.pack(pady=10)

def on_drop(event):
    files = root.tk.splitlist(event.data)
    for f in files:
        add_file_to_queue_from_path(f, file_listbox)

drop_label.drop_target_register(DND_FILES)
drop_label.dnd_bind('<<Drop>>', on_drop)

# Dropdown
dropdown_frame = tk.Frame(root)
dropdown_frame.pack(pady=5)

tk.Label(dropdown_frame, text="Interval (minutes):", font=("Arial", 11)).pack(side="left", padx=5)
interval_menu = tk.OptionMenu(dropdown_frame, interval_var, "5", "7.5", "10", "12")
interval_menu.config(width=6, font=("Arial", 11))
interval_menu.pack(side="left")

# Start Button
btn = tk.Button(root, text="Start", font=("Arial", 14), command=lambda: process_files(status_label, progress_bar, interval_var, output_box))
btn.pack(pady=10)

# Stop Button
stop_btn = tk.Button(root, text="Stop Processing", font=("Arial", 12), state="disabled", command=stop_processing)
stop_btn.pack(pady=2)

# Progress Bar
progress_bar = ttk.Progressbar(root, orient="horizontal", length=450, mode="determinate")
progress_bar.pack(pady=10)

# Output Box (read-only)
tk.Label(root, text="Result:", font=("Arial", 11)).pack()
output_box = tk.Text(root, height=11, width=70, wrap="word", bg="#E8E8E8", fg="black", font=("Courier", 10), state="disabled")
output_box.pack(pady=5)

# Copy Button
copy_btn = tk.Button(root, text="Copy Cue Points", font=("Arial", 12), command=lambda: copy_to_clipboard(output_box))
copy_btn.pack(pady=5)

root.mainloop()
