from flask import Blueprint, render_template, request, redirect, url_for, flash
import json
import os
import uuid
import qrcode

court_bp = Blueprint("court", __name__, template_folder="../templates")

DATA_FILE = os.path.join(os.path.dirname(__file__), "../data/data.json")
root_ip = "http://localhost:5000/"


def load_courts():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_courts(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


@court_bp.route("/")
def index():
    courts = load_courts()
    for key, court in courts.items():
        os.makedirs(f"static/out_images/{court.get('id')}", exist_ok=True)
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data(
            f"{root_ip}#{court.get('id')}"
        )  # hoặc có thể là 1 URL chứa new_id nếu muốn
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        img.save(f"static/out_images/{court.get('id')}/qr.png")
        court["qr"] = f"static/out_images/{court.get('id')}/qr.png"
    return render_template("court_list.html", courts=courts)


@court_bp.route("/add", methods=["GET", "POST"])
def add_court():
    if request.method == "POST":
        data = load_courts()
        new_id = str(uuid.uuid4())

        data[new_id] = {
            "id": new_id,
            "name": request.form["name"],
            "disk": request.form["disk"],
            "court1": {
                "name": request.form["court1_name"],
                "url": request.form["court1_url"],
                "corner_points": json.loads(request.form["court1_corner_points"]),
                "dist_coeffs": json.loads(request.form["court1_dist_coeffs"]),
                "crop_position": json.loads(request.form["court1_crop_position"]),
            },
            "court2": {
                "name": request.form["court2_name"],
                "url": request.form["court2_url"],
                "corner_points": json.loads(request.form["court2_corner_points"]),
                "dist_coeffs": json.loads(request.form["court2_dist_coeffs"]),
                "crop_position": json.loads(request.form["court2_crop_position"]),
            }
        }
        save_courts(data)
        output_video_dir = f"output_videos/{new_id}"
        output_image_dir = f"out_images/{new_id}"
        history_video_dir1 = f'history_videos/{new_id}/court1'
        os.makedirs(history_video_dir1, exist_ok=True)
        history_video_dir2 = f'history_videos/{new_id}/court2'
        os.makedirs(history_video_dir2, exist_ok=True)
        
        os.makedirs(output_image_dir, exist_ok=True)
        os.makedirs(output_video_dir, exist_ok=True)
        flash("Thêm sân thành công!", "success")
        return redirect(url_for("court.index"))
    return render_template("court_form.html", action="add", court=None)


@court_bp.route("/edit/<court_id>", methods=["GET", "POST"])
def edit_court(court_id):
    data = load_courts()
    if court_id not in data:
        flash("Không tìm thấy sân!", "danger")
        return redirect(url_for("court.index"))
    if request.method == "POST":
        print((request.form))
        data[court_id] = {
            "id": court_id,
            "name": request.form["name"],
            "disk": request.form["disk"],
            "court1": {
                "name": request.form["court1_name"],
                "url": request.form["court1_url"],
                "corner_points": json.loads(request.form["court1_corner_points"]),
                "dist_coeffs": json.loads(request.form["court1_dist_coeffs"]),
                "crop_position": json.loads(request.form["court1_crop_position"]),
            },
            "court2": {
                "name": request.form["court2_name"],
                "url": request.form["court2_url"],
                "corner_points": json.loads(request.form["court2_corner_points"]),
                "dist_coeffs": json.loads(request.form["court2_dist_coeffs"]),
                "crop_position": json.loads(request.form["court2_crop_position"]),
            }
        }
        save_courts(data)
        flash("Cập nhật thành công!", "success")
        return redirect(url_for("court.index"))
    return render_template("court_form.html", action="edit", court=data[court_id])


@court_bp.route("/delete/<court_id>", methods=["POST"])
def delete_court(court_id):
    data = load_courts()
    if court_id in data:
        del data[court_id]
        save_courts(data)
        flash("Đã xóa sân!", "success")
    else:
        flash("Không tìm thấy sân!", "danger")
    return redirect(url_for("court.index"))
