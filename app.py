from flask import Flask, render_template, request, redirect, url_for
from werkzeug.utils import secure_filename
import boto3
import pymysql
import os
from datetime import datetime
from dotenv import load_dotenv

# Load konfigurasi dari .env
load_dotenv()

app = Flask(__name__)

# Setup koneksi S3
s3_client = boto3.client(
    's3',
    aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
    aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
    region_name=os.getenv('AWS_REGION')
)
BUCKET_NAME = os.getenv('AWS_BUCKET_NAME')

# Fungsi Helper Koneksi Database
def get_db_connection():
    return pymysql.connect(
        host=os.getenv('DB_HOST'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        database=os.getenv('DB_NAME'),
        cursorclass=pymysql.cursors.DictCursor
    )

# Fungsi Helper Format Ukuran File
def format_size(size_in_bytes):
    if size_in_bytes < 1024 * 1024:
        return f"{round(size_in_bytes / 1024, 2)} KB"
    return f"{round(size_in_bytes / (1024 * 1024), 2)} MB"

# FITUR 2: LIST FILE 
@app.route('/')
def index():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM files ORDER BY id DESC")
    files = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('index.html', files=files)

# FITUR 1: UPLOAD FILE 
# FITUR 1: UPLOAD FILE
@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return redirect(request.url)
    
    file = request.files['file']
    if file.filename == '':
        return redirect(url_for('index'))

    if file:
        filename = secure_filename(file.filename)
        try:
            # 1. HITUNG UKURAN FILE DULU SEBELUM DI-UPLOAD
            file.seek(0, os.SEEK_END)
            file_size_bytes = file.tell()
            file_size = format_size(file_size_bytes)
            
            # 2. KEMBALIKAN POINTER FILE KE AWAL (Nol)
            # Ini sangat penting! Kalau tidak, S3 akan mengira filenya kosong (0 byte)
            file.seek(0)
            
            # 3. UPLOAD KE S3
            s3_client.upload_fileobj(
                file, BUCKET_NAME, filename,
                ExtraArgs={"ContentType": file.content_type}
            )
            
            # 4. BUAT URL S3 & AMBIL TANGGAL
            file_url = f"https://{BUCKET_NAME}.s3.{os.getenv('AWS_REGION')}.amazonaws.com/{filename}"
            upload_date = datetime.now().strftime('%Y-%m-%d')
            
            # 5. SIMPAN METADATA KE RDS
            conn = get_db_connection()
            cursor = conn.cursor()
            sql = "INSERT INTO files (file_name, file_url, file_size, upload_date) VALUES (%s, %s, %s, %s)"
            cursor.execute(sql, (filename, file_url, file_size, upload_date))
            conn.commit()
            cursor.close()
            conn.close()
            
            print("Upload dan simpan DB Sukses!") # Penanda di terminal kalau berhasil
            
        except Exception as e:
            print("Error saat upload:", e)
            
        return redirect(url_for('index'))

# FITUR 4: DELETE FILE upload
@app.route('/delete/<int:id>', methods=['POST'])
def delete_file(id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM files WHERE id = %s", (id,))
    file_record = cursor.fetchone()
    
    if file_record:
        filename = file_record['file_name']
        try:
            # Hapus dari S3 [cite: 68]
            s3_client.delete_object(Bucket=BUCKET_NAME, Key=filename)
            # Hapus dari RDS [cite: 70]
            cursor.execute("DELETE FROM files WHERE id = %s", (id,))
            conn.commit()
        except Exception as e:
            print("Error saat menghapus:", e)
            
    cursor.close()
    conn.close()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)