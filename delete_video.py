import os
import time
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from config import LOG_FILE, var_videos, history_videos
import json

VIDEO_RECORDS_FILE = "data/video_files.txt"
VIDEO_RECORDS_HISTORY_FILE = "data/video_files_history.txt"

# Tạo thư mục data nếu chưa có
os.makedirs("data", exist_ok=True)


def log(message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] {message}\n")


def read_video_records(file_path):
    """Đọc các record video từ file txt (JSON lines format)"""
    records = []
    if not os.path.exists(file_path):
        return records
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        record = json.loads(line)
                        records.append(record)
                    except json.JSONDecodeError:
                        continue
    except Exception as e:
        log(f"Lỗi đọc file {file_path}: {e}")
    
    return records


def write_video_records(file_path, records):
    """Ghi các record video vào file txt (JSON lines format)"""
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as e:
        log(f"Lỗi ghi file {file_path}: {e}")


def delete_videos(record_file: str, days_or_minutes: int, unit: str):
    """
    record_file: 'video_files.txt' hoặc 'video_files_history.txt'
    days_or_minutes: số ngày hoặc phút để giữ lại
    unit: 'days' hoặc 'minutes'
    """
    try:
        file_path = f"data/{record_file}"
        
        if unit == "minutes":
            cutoff_time = int(
                (datetime.now() - timedelta(minutes=days_or_minutes)).timestamp()
            )
        elif unit == "days":
            cutoff_time = int(
                (datetime.now() - timedelta(days=days_or_minutes)).timestamp()
            )
        else:
            raise ValueError("Unit phải là 'days' hoặc 'minutes'")

        # Đọc tất cả records từ file
        all_records = read_video_records(file_path)
        
        # Lọc các record cần xóa (start_time <= cutoff_time)
        records_to_delete = [
            record for record in all_records
            if record.get("start_time", 0) <= cutoff_time
        ]
        
        # Giữ lại các record không cần xóa
        records_to_keep = [
            record for record in all_records
            if record.get("start_time", 0) > cutoff_time
        ]

        deleted_count = 0
        failed_count = 0

        # Xóa các file video
        for record in records_to_delete:
            try:
                file_path_video = record.get("file_path", "")
                if file_path_video and os.path.exists(file_path_video):
                    os.remove(file_path_video)
                    log(f"[{record_file}] Xóa thành công file: {file_path_video}")
                    deleted_count += 1
                elif file_path_video:
                    log(f"[{record_file}] File không tồn tại: {file_path_video}")
                    deleted_count += 1  # Vẫn đếm là đã xóa record
                else:
                    log(f"[{record_file}] Không có file_path trong record")
                    deleted_count += 1
            except Exception as e:
                log(f"[{record_file}] Lỗi khi xóa file {record.get('file_path', '')}: {e}")
                failed_count += 1

        # Ghi lại file txt với các record còn lại
        write_video_records(file_path, records_to_keep)
        
        log(
            f"[{record_file}] Đã xóa {deleted_count} file, {failed_count} file thất bại, đã cập nhật file txt"
        )
        
        delete_remain_file(cutoff_time, unit)
    except Exception as e:
        log(f"Lỗi trong delete_videos({record_file}): {e}")


def delete_remain_file(cutoff_time: int, unit: str):
    """Xóa các file video còn sót lại trong thư mục nhưng không có trong record"""
    try:
        with open("data/data.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        log(f"Lỗi đọc data.json: {e}")
        return

    for court_id, court in data.items():
        disk = court.get("disk", "D")
        if not disk.endswith(":"):
            disk += ":"

        if unit == "days":
            path_root = os.path.join(disk, history_videos, court_id)
            log_prefix = "[history_videos]"
        elif unit == "minutes":
            path_root = os.path.join(disk, var_videos, court_id)
            log_prefix = "[var_videos]"
        else:
            log(f"Unit không hợp lệ: {unit}")
            continue

        if not os.path.exists(path_root):
            log(f"{log_prefix} Thư mục không tồn tại: {path_root}")
            continue

        for sub in os.listdir(path_root):
            sub_path = os.path.join(path_root, sub)
            if not os.path.isdir(sub_path):
                continue
            for file_name in os.listdir(sub_path):
                file_path = os.path.join(sub_path, file_name)
                try:
                    timestamp = int(file_name.replace(".mp4", ""))
                    if timestamp <= cutoff_time:
                        if os.path.exists(file_path):
                            os.remove(file_path)
                            log(f"{log_prefix} Xóa thành công file: {file_path}")
                        else:
                            log(f"{log_prefix} File không tồn tại: {file_path}")
                except Exception as e:
                    log(f"{log_prefix} Lỗi khi xóa file {file_name}: {e}")


if __name__ == "__main__":
    print("Bắt đầu tiến trình dọn dữ liệu cũ...")
    while True:
        log("=== Bắt đầu dọn dữ liệu cũ ===")

        with ThreadPoolExecutor(max_workers=2) as executor:
            executor.submit(delete_videos, "video_files.txt", 10, "minutes")
            
        log("=== Hoàn tất, chờ 10 phút nữa ===\n")
        time.sleep(600)