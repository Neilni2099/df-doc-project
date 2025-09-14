import os
import uuid
from flask import Flask, render_template, request, send_from_directory, redirect, url_for, flash, send_file
import qrcode
import csv
import random
from PIL import Image, ImageDraw, ImageFont
import datetime
import shutil

UPLOAD_FOLDER = 'static/uploads'
QRCODE_FOLDER = 'static/qrcodes'
ALLOWED_EXTENSIONS = {'pdf'}

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['QRCODE_FOLDER'] = QRCODE_FOLDER
app.secret_key = 'replace_with_a_random_secret_key'

def write_log(action, original_filename, uuid_filename, code, version, remark, ip):
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs.csv')
    need_header = not os.path.exists(log_path)
    if not need_header:
        with open(log_path, 'r', encoding='utf-8') as f_check:
            first_line = f_check.readline()
            need_header = first_line.strip() != "操作,时间,原文件名,UUID文件名,编号,版本号,备注,IP"
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(log_path, 'a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        if need_header:
            writer.writerow(["操作", "时间", "原文件名", "UUID文件名", "编号", "版本号", "备注", "IP"])
        writer.writerow([action, now, original_filename, uuid_filename, code, version, remark, ip])

@app.route('/', methods=['GET'])
def index():
    return render_template('index.html')

@app.route('/clear_all', methods=['POST'])
def clear_all():
    # 清空csv和日志
    for fname in ['../pdf_list.csv', '../logs.csv']:
        fpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), fname)
        if os.path.exists(fpath):
            with open(fpath, 'w', encoding='utf-8') as f:
                f.truncate(0)
    # 清空上传和二维码目录
    for folder in [app.config['UPLOAD_FOLDER'], app.config['QRCODE_FOLDER']]:
        abs_folder = os.path.join(app.root_path, folder)
        if os.path.exists(abs_folder):
            for file in os.listdir(abs_folder):
                file_path = os.path.join(abs_folder, file)
                if os.path.isfile(file_path):
                    os.remove(file_path)
    return render_template('index.html', message="所有历史数据已清空！")

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def generate_unique_code(csv_path, length=6):
    """生成唯一6位编号，避免重复"""
    used_codes = set()
    if os.path.exists(csv_path):
        with open(csv_path, newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            for row in reader:
                if len(row) >= 2:
                    used_codes.add(row[1])
    while True:
        code = '{:06d}'.format(random.randint(0, 999999))
        if code not in used_codes:
            return code

@app.route('/upload', methods=['GET', 'POST'])
def upload_file():
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('未选择文件')
            return redirect(request.url)
        file = request.files['file']
        version = request.form.get('version', '').strip()
        remark = request.form.get('remark', '').strip()
        if file.filename == '':
            flash('未选择文件')
            return redirect(request.url)
        if file and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            unique_id = str(uuid.uuid4())
            filename = f"{unique_id}.{ext}"
            abs_upload_folder = os.path.join(app.root_path, app.config['UPLOAD_FOLDER'])
            abs_qrcode_folder = os.path.join(app.root_path, app.config['QRCODE_FOLDER'])
            os.makedirs(abs_upload_folder, exist_ok=True)
            os.makedirs(abs_qrcode_folder, exist_ok=True)
            file_path = os.path.join(abs_upload_folder, filename)
            file.save(file_path)
            download_url = url_for('download_file', filename=filename)
            csv_path = os.path.join(app.root_path, '..', 'pdf_list.csv')
            csv_path = os.path.abspath(csv_path)
            original_filename = file.filename

            # 读取csv为dict: {原文件名: (uuid文件名, 编号, 版本号, 备注)}
            csv_records = {}
            if os.path.exists(csv_path):
                with open(csv_path, newline='', encoding='utf-8') as f:
                    reader = csv.reader(f)
                    for row in reader:
                        if len(row) >= 2:
                            if len(row) >= 5:
                                csv_records[row[2]] = (row[0], row[1], row[3], row[4])
                            elif len(row) == 3:
                                csv_records[row[2]] = (row[0], row[1], '', '')
                            else:
                                csv_records[row[0]] = (row[0], row[1], '', '')

            if original_filename in csv_records:
                old_uuid_filename, code, _, _ = csv_records[original_filename]
                filename = old_uuid_filename
                unique_id = filename.rsplit('.', 1)[0]
                file_path = os.path.join(abs_upload_folder, filename)
                file.save(file_path)
                download_url = url_for('download_file', filename=filename)
                def make_qrcode_with_code(data, code, save_path):
                    qr_img = qrcode.make(data).convert("RGB")
                    width, height = qr_img.size
                    try:
                        font = ImageFont.truetype("arial.ttf", 32)
                    except:
                        font = ImageFont.load_default()
                    text = code
                    dummy_img = Image.new("RGB", (width, 50), "white")
                    draw = ImageDraw.Draw(dummy_img)
                    bbox = draw.textbbox((0, 0), text, font=font)
                    text_width = bbox[2] - bbox[0]
                    text_height = bbox[3] - bbox[1]
                    new_img = Image.new("RGB", (width, height + text_height + 16), "white")
                    new_img.paste(qr_img, (0, 0))
                    draw = ImageDraw.Draw(new_img)
                    draw.text(((width - text_width) // 2, height + 8), text, fill="black", font=font)
                    new_img.save(save_path)
                qr_path = os.path.join(abs_qrcode_folder, f"{unique_id}.png")
                make_qrcode_with_code(request.url_root.strip('/') + download_url, code, qr_path)
                need_header = True
                if os.path.exists(csv_path):
                    with open(csv_path, 'r', encoding='utf-8') as f_check:
                        first_line = f_check.readline()
                        if first_line.strip() == "UUID文件名,编号,原文件名,版本号,备注":
                            need_header = False
                with open(csv_path, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f)
                    if need_header:
                        writer.writerow(["UUID文件名", "编号", "原文件名", "版本号", "备注"])
                    for k, (uuid_fn, c, v, r) in csv_records.items():
                        if k == original_filename:
                            writer.writerow([filename, code, original_filename, version, remark])
                            write_log("覆盖", original_filename, filename, code, version, remark, request.remote_addr)
                            continue
                        writer.writerow([uuid_fn, c, k, v, r])
            else:
                code = generate_unique_code(csv_path)
                filename = f"{unique_id}.{ext}"
                file_path = os.path.join(abs_upload_folder, filename)
                file.save(file_path)
                download_url = url_for('download_file', filename=filename)
                def make_qrcode_with_code(data, code, save_path):
                    qr_img = qrcode.make(data).convert("RGB")
                    width, height = qr_img.size
                    try:
                        font = ImageFont.truetype("arial.ttf", 32)
                    except:
                        font = ImageFont.load_default()
                    text = code
                    dummy_img = Image.new("RGB", (width, 50), "white")
                    draw = ImageDraw.Draw(dummy_img)
                    bbox = draw.textbbox((0, 0), text, font=font)
                    text_width = bbox[2] - bbox[0]
                    text_height = bbox[3] - bbox[1]
                    new_img = Image.new("RGB", (width, height + text_height + 16), "white")
                    new_img.paste(qr_img, (0, 0))
                    draw = ImageDraw.Draw(new_img)
                    draw.text(((width - text_width) // 2, height + 8), text, fill="black", font=font)
                    new_img.save(save_path)
                qr_path = os.path.join(abs_qrcode_folder, f"{unique_id}.png")
                make_qrcode_with_code(request.url_root.strip('/') + download_url, code, qr_path)
                need_header = not os.path.exists(csv_path)
                if not need_header:
                    with open(csv_path, 'r', encoding='utf-8') as f_check:
                        first_line = f_check.readline()
                        if first_line.strip() == "UUID文件名,编号,原文件名,版本号,备注":
                            need_header = False
                        else:
                            need_header = True
                with open(csv_path, 'a', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f)
                    if need_header:
                        writer.writerow(["UUID文件名", "编号", "原文件名", "版本号", "备注"])
                    writer.writerow([filename, code, original_filename, version, remark])
                write_log("上传", original_filename, filename, code, version, remark, request.remote_addr)
            return render_template('upload.html', qr_img=f"qrcodes/{unique_id}.png", download_url=download_url, code=code)
        else:
            flash('仅支持PDF文件')
            return redirect(request.url)
    return render_template('upload.html')

@app.route('/manage', methods=['GET'])
def manage():
    csv_path = os.path.join(app.root_path, '..', 'pdf_list.csv')
    pdf_list = []
    if os.path.exists(csv_path):
        with open(csv_path, newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            for i, row in enumerate(reader):
                if i == 0 and row and "编号" in row:
                    continue
                if len(row) >= 5:
                    pdf_list.append(row[:5])
                elif len(row) == 3:
                    pdf_list.append(row + ["", ""])
                elif len(row) == 2:
                    pdf_list.append(row + ["", "", ""])
    return render_template('manage.html', pdf_list=pdf_list)

@app.route('/delete/<uuid>', methods=['POST'])
def delete_pdf(uuid):
    upload_folder = os.path.join(app.root_path, app.config['UPLOAD_FOLDER'])
    qrcode_folder = os.path.join(app.root_path, app.config['QRCODE_FOLDER'])
    pdf_path = None
    qrcode_path = None
    csv_path = os.path.join(app.root_path, '..', 'pdf_list.csv')
    new_rows = []
    deleted = False
    if os.path.exists(csv_path):
        with open(csv_path, newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            for i, row in enumerate(reader):
                if i == 0 and row and "编号" in row:
                    new_rows.append(row)
                    continue
                if len(row) >= 1 and row[0].startswith(uuid):
                    pdf_path = os.path.join(upload_folder, row[0])
                    qrcode_path = os.path.join(qrcode_folder, uuid + ".png")
                    deleted = True
                    continue
                new_rows.append(row)
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        for row in new_rows:
            writer.writerow(row)
    if pdf_path and os.path.exists(pdf_path):
        os.remove(pdf_path)
    if qrcode_path and os.path.exists(qrcode_path):
        os.remove(qrcode_path)
    if deleted:
        write_log("删除", row[2] if len(row) > 2 else "", row[0], row[1] if len(row) > 1 else "", row[3] if len(row) > 3 else "", row[4] if len(row) > 4 else "", request.remote_addr)
    return redirect(url_for('manage'))

@app.route('/logs', methods=['GET'])
def logs():
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs.csv')
    logs = []
    if os.path.exists(log_path):
        with open(log_path, newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            for i, row in enumerate(reader):
                if i == 0 and row and "操作" in row:
                    continue
                if len(row) >= 8:
                    logs.append(row[:8])
    return render_template('logs.html', logs=logs)

@app.route('/download/<filename>')
def download_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)

if __name__ == '__main__':
    app.run(debug=True)