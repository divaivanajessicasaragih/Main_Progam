import mysql.connector
from datetime import datetime,timedelta
import time
from escpos.printer import Usb
from generate_qrcode import generateQr
import qrcode
from PIL import Image
import json

p = Usb(0x28e9,0x0289)

def cetakQr():
	#qr_data=json.dumps(data)
	#qr=qrcode.QRCode(version=4,box_size=8,border=2)
	#qr.add_data(qr_data)
	#qr.make(fit=True)
	#img=qr.make_image(fill_color="black",back_color="white")
	#img.save("qr.png")
	#canvas_width=384
	#img=Image.open("qr.png")
	#img=img.resize((280,280))
	#canvas=Image.new("1", (384,280), 1)
	#canvas.paste(img,(55,0))
	#canvas.save("centered_qr.png")
	p.image("karcis.png")
	p.cut()

DB_CONFIG = {
    "host":"localhost",      # Sama mesin = localhost
    "user": "diva",   #root 
    "password": "123456",
    "database": "db_foto",
    "time_zone": "+07:00"    
}



def kirim_data_masuk(plat: str, path_foto: str):
    conn = None
    cursor = None
    try:
        with open(path_foto, "rb") as f:
            foto_binary = f.read()

        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        waktuNow=datetime.now() + timedelta(hours=7)
        print(waktuNow)
        sql = """INSERT INTO parkir_log (plat, foto, foto_mime, jam_masuk, status)
                 VALUES (%s, %s, %s, %s, %s)"""
        cursor.execute(sql, (plat, foto_binary, "image/jpeg", waktuNow, "masuk"))
        conn.commit()

        record_id = cursor.lastrowid
        print(f"[OK] Masuk tersimpan: {plat} | ID: {record_id}")
        #generateQr(record_id,plat)
        waktu_masuk = waktuNow.strftime("%d-%m-%Y %H:%M:%S")
        data ={"id" : record_id, "plat" : plat,"Jenis": "Motor", "Waktu":waktu_masuk}
        generateQr(data)
        cetakQr()
        return record_id

    except mysql.connector.Error as e:
        print(f"[ERROR] {e}")
        return None

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()
            
            
def kirim_data_keluar(plat: str):
    conn = None
    cursor = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        waktuNow=datetime.now() + timedelta(hours=7)
        jam_keluar = waktuNow

        # Ambil ID terakhir yang statusnya masih "masuk"
        cursor.execute("""
            SELECT id, jam_masuk FROM parkir_log
            WHERE plat = %s AND status = 'masuk'
            ORDER BY jam_masuk DESC
            LIMIT 1
        """, (plat,))
        
        row = cursor.fetchone()

        if not row:
            print(f"[WARNING] Data masuk tidak ditemukan untuk {plat}")
            return False

        id_masuk = row[0]
        jam_masuk = row[1]

        # Hitung durasi
        selisih = jam_keluar - jam_masuk
        mnt = int(selisih.total_seconds() // 60)
        durasi_str = f"{mnt // 60}j {mnt % 60}m"

        # Update data keluar
        #cursor.execute("""
         #   UPDATE parkir_log
        #    SET jam_keluar=%s, durasi=%s, status='keluar'
        #    WHERE id=%s
        #""", (jam_keluar, durasi_str, id_masuk))

        #conn.commit()
        

        print(f"[OK] Keluar: {plat} | ID: {id_masuk} | Durasi: {durasi_str}")
        return True

    except mysql.connector.Error as e:
        print(f"[ERROR] {e}")
        return False

    finally:
        if cursor: cursor.close()
        if conn and conn.is_connected(): conn.close()
        
def kirim_data_qr(plat: str):
    conn = None
    cursor = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        waktuNow=datetime.now() + timedelta(hours=7)
        jam_keluar = waktuNow

        # Ambil ID terakhir yang statusnya masih "masuk"
        cursor.execute("""
            SELECT id, jam_masuk FROM parkir_log
            WHERE id = %s AND status = 'masuk'
            ORDER BY jam_masuk DESC
            LIMIT 1
        """, (plat,))
        
        row = cursor.fetchone()

        if not row:
            print(f"[WARNING] Data masuk tidak ditemukan untuk {plat}")
            return False

        id_masuk = row[0]
        jam_masuk = row[1]

        # Hitung durasi
        selisih = jam_keluar - jam_masuk
        mnt = int(selisih.total_seconds() // 60)
        durasi_str = f"{mnt // 60}j {mnt % 60}m"

        # Update data keluar
        cursor.execute("""
            UPDATE parkir_log
            SET jam_keluar=%s, durasi=%s, status='keluar'
            WHERE id=%s
        """, (jam_keluar, durasi_str, id_masuk))

        conn.commit()
        

        print(f"[OK] Keluar: {plat} | ID: {id_masuk} | Durasi: {durasi_str}")
        return True

    except mysql.connector.Error as e:
        print(f"[ERROR] {e}")
        return False

    finally:
        if cursor: cursor.close()
        if conn and conn.is_connected(): conn.close()

def kirim_data_keluar1(plat: str):
    conn = None
    cursor = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        jam_keluar = datetime.now()

        # Ambil ID terakhir yang statusnya masih "masuk"
        cursor.execute("""
            SELECT id, jam_masuk FROM parkir_log
            WHERE plat = %s AND status = 'masuk'
            ORDER BY jam_masuk DESC
            LIMIT 1
        """, (plat,))
        
        row = cursor.fetchone()

        if not row:
            print(f"[WARNING] Data masuk tidak ditemukan untuk {plat}")
            return

        id_masuk = row[0]
        jam_masuk = row[1]

        # Hitung durasi
        selisih = jam_keluar - jam_masuk
        mnt = int(selisih.total_seconds() // 60)
        durasi_str = f"{mnt // 60}j {mnt % 60}m"

        # Update data keluar
        cursor.execute("""
            UPDATE parkir_log
            SET jam_keluar=%s, durasi=%s, status='keluar'
            WHERE id=%s
        """, (jam_keluar, durasi_str, id_masuk))

        conn.commit()

        print(f"[OK] Keluar: {plat} | ID: {id_masuk} | Durasi: {durasi_str}")

    except mysql.connector.Error as e:
        print(f"[ERROR] {e}")

    finally:
        if cursor: cursor.close()
        if conn and conn.is_connected(): conn.close()       


if __name__ == "__main__":
    # Contoh mobil masuk
    id_data = kirim_data_masuk("A 1234 XY", "D:\\kuliah JTD\\Rakitriset\\Diva\\Screenshot 2024-07-08 152759.png")

    # Simulasi delay (misal 5 detik)
    import time
    time.sleep(4)

    # Mobil keluar
    kirim_data_keluar( "A 1234 XY")
