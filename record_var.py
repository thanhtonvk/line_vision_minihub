import os
import cv2
import time
import sys
import threading
from multiprocessing import Process, Queue
from modules.court_manager import load_courts
from config import var_videos, history_videos
import json
from datetime import datetime
import socket

# === Cấu hình ===
OUTPUT_VIDEO_DIR = "var_videos"
SEGMENT_DURATION = 5
CHECK_INTERVAL = 10  # giây
MAX_RETRY = 1
VIDEO_RECORDS_FILE = "data/video_files.txt"

# Tạo thư mục data nếu chưa có
os.makedirs("data", exist_ok=True)


def log(message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open("record_var.log", "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] {message}\n")


def txt_writer_process(log_queue):
    """Ghi các record video vào file txt (JSON lines format)"""
    while True:
        try:
            record = log_queue.get()
            if record == "STOP":
                break

            id, court_name, file_path, start_time, duration = record

            # Tạo record dict
            record_dict = {
                "court_id": id,
                "court_name": court_name,
                "file_path": file_path,
                "start_time": start_time,
                "duration": duration
            }

            # Ghi vào file txt (JSON lines format)
            with open(VIDEO_RECORDS_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(record_dict, ensure_ascii=False) + "\n")

        except Exception as e:
            log(f"[TXT] Lỗi ghi file txt: {e}")


def enqueue_video_record(log_queue, id, court_name, file_path, start_time, duration):
    log_queue.put((id, court_name, file_path, start_time, duration))


def record_rtsp_continuous(
    disk, id_cam, court_number, rtsp_url, log_queue, segment_duration=5
):

    reconnect_delay = 5  # Thời gian nghỉ giữa các lần thử reconnect
    max_retry_read_fail = 30  # Số lần đọc lỗi liên tiếp trước khi reconnect

    while True:
        if "rtsp" not in rtsp_url:
            continue

        cap = cv2.VideoCapture(rtsp_url)
        if not cap.isOpened():
            time.sleep(reconnect_delay)
            continue

        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps <= 0 or fps is None:
            fps = 25

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        codec = cv2.VideoWriter_fourcc(*"mp4v")

        frame_count = 0
        max_frames = int(fps * segment_duration)

        cam_output_dir = os.path.join(disk, OUTPUT_VIDEO_DIR, id_cam, court_number)
        os.makedirs(cam_output_dir, exist_ok=True)

        timestamp = int(time.time())
        video_path = os.path.join(cam_output_dir, f"{timestamp}.mp4")
        out = cv2.VideoWriter(video_path, codec, fps, (width, height))

        log(f"[🎥] {id_cam}, {court_number}: Ghi {video_path}")
        failed_read_count = 0

        while True:
            ret, frame = cap.read()
            if not ret or frame is None:
                failed_read_count += 1
                time.sleep(0.5)

                if failed_read_count >= max_retry_read_fail:
                    log(f"[⚠️] {id_cam}, {court_number}: Lỗi đọc frame quá nhiều, reconnect lại.")
                    break  # Thoát vòng while → reconnect lại
                continue

            failed_read_count = 0  # Reset khi đọc thành công

            out.write(frame)
            frame_count += 1

            if frame_count >= max_frames:
                out.release()
                enqueue_video_record(
                    log_queue,
                    id=id_cam,
                    court_name=court_number,
                    file_path=video_path.replace("\\", "/"),
                    start_time=timestamp,
                    duration=segment_duration,
                )
                timestamp = int(time.time())
                video_path = os.path.join(cam_output_dir, f"{timestamp}.mp4")
                out = cv2.VideoWriter(video_path, codec, fps, (width, height))
                frame_count = 0

        # Khi lỗi quá nhiều hoặc mất kết nối, thoát vòng while để reconnect
        cap.release()
        out.release()
        log(f"[🔁] Đã đóng stream và sẽ reconnect: {id_cam}, {court_number}")
        time.sleep(reconnect_delay)


def check_internet():
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=5)
        return True
    except OSError:
        log("Mất kết nối Internet.")
        return False


# ========= Hàm record ============
def record_all_court(log_queue):
    processes = []
    courts = load_courts()

    for key, court_group in courts.items():
        court1_data = court_group.get("court1")
        court2_data = court_group.get("court2")
        disk = court_group.get("disk", "D") + ":\\"

        if court1_data and court1_data.get("url"):
            p = Process(
                target=record_rtsp_continuous,
                args=(disk, key, "court1", court1_data["url"], log_queue),
            )
            p.start()
            processes.append(p)

        if (
            court2_data
            and court2_data.get("url")
            and court2_data["url"] != court1_data.get("url")
        ):
            p = Process(
                target=record_rtsp_continuous,
                args=(disk, key, "court2", court2_data["url"], log_queue),
            )
            p.start()
            processes.append(p)

    return processes


# ======= Giám sát mạng =========
def monitor_internet(processes_ref, log_queue):
    retry = 0
    while True:
        time.sleep(CHECK_INTERVAL)
        if check_internet():
            retry = 0
        else:
            retry += 1
            log(f"Mất kết nối Internet ({retry}/{MAX_RETRY})")
            if retry >= MAX_RETRY:
                log("Mất kết nối quá 3 lần. Đang khởi động lại các camera...")

                # Dừng các tiến trình cũ
                for p in processes_ref[:]:
                    if p.is_alive():
                        p.terminate()
                        p.join()

                processes_ref.clear()

                # Dọn log_queue nếu cần
                while not log_queue.empty():
                    try:
                        log_queue.get_nowait()
                    except:
                        break

                # Khởi động lại các court
                new_processes = record_all_court(log_queue)
                processes_ref.extend(new_processes)
                log(f"Đã khởi động lại {len(new_processes)} camera.")
                retry = 0


# ======== Main =========
if __name__ == "__main__":
    print("🚀 Khởi động ghi video var...")
    log("✅ Bắt đầu ghi video records vào file txt.")
    video_log_queue = Queue()

    # Bắt đầu tiến trình ghi file txt
    txt_process = Process(target=txt_writer_process, args=(video_log_queue,))
    txt_process.start()

    try:
        # Bắt đầu ghi tất cả court
        processes = record_all_court(video_log_queue)

        # Bắt đầu luồng giám sát Internet
        monitor_thread = threading.Thread(
            target=monitor_internet, args=(processes, video_log_queue), daemon=True
        )
        monitor_thread.start()

        log(f"Khởi động thành công {len(processes)} camera.")
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        log("Đang tắt các tiến trình...")
        for p in processes:
            p.terminate()
        video_log_queue.put("STOP")
        txt_process.join()
        log("Đã dừng toàn bộ. Thoát chương trình.")
        sys.exit(0)

    except Exception as e:
        log(f"Lỗi chính: {e}")
        for p in processes:
            p.terminate()
        video_log_queue.put("STOP")
        txt_process.join()
        sys.exit(1)