import cv2

import PIL.Image
if not hasattr(PIL.Image, 'ANTIALIAS'):
    PIL.Image.ANTIALIAS = PIL.Image.Resampling.LANCZOS
    
import easyocr
import time
import re
import serial
#import Jetson.GPIO as GPIO
import json

from ultralytics import YOLO
from kirim import kirim_data_masuk , kirim_data_keluar,kirim_data_qr
from collections import deque, Counter
from pyzbar.pyzbar import decode

# Buffer untuk stabilisasi OCR
buffer_text = deque(maxlen=5)
confirm_threshold = 2

# Path Tesseract
print("Cek 1")
#pytesseract.pytesseract.tesseract_cmd = r'/usr/bin/tesseract'

# Load model YOLO
print("Cek 2")
model = YOLO("divabest.engine", task="detect")

# =====================================================
# UART
# =====================================================

SERIAL_PORT = '/dev/ttyUSB0'
BAUDRATE = 115200

ser = serial.Serial(
    port=SERIAL_PORT,
    baudrate=BAUDRATE,
    timeout=0.2
)



# =====================================================
# UART FUNCTION
# =====================================================
def kirimSer(k, kt):
	
    data = {
        "kd": k,
        "ket": kt}
    msg = json.dumps(data) + "\n"
    ser.write(msg.encode())
    print(f"Kirim: {msg}")

def kirim_dan_tunggu_ack(pesan):
    while True:
        kirimSer(pesan,"OK")
        #ser.write((pesan + "\n").encode())
        print(f"Kirim: {pesan}")
        start = time.time()
        while time.time() - start < 1:
            if ser.in_waiting:
                balasan = ser.readline().decode().strip()
                print("Balasan:", balasan)
                if balasan == pesan:
                    print(f"ACK {pesan} diterima")
                    return True


reader = easyocr.Reader(['en'], gpu=True, verbose=False)


def extract_text_from_image(image):
    # 1. Ubah ke Grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    
    # 2. Ambil detail=1 (Bawaan EasyOCR) agar mendapatkan koordinat box
    # Format return: [([[x0,y0], [x1,y1], [x2,y2], [x3,y3]], text, confidence), ...]
    results = reader.readtext(gray)
    #results = reader.readtext(gray, allowlist='ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')
    
    if not results:
        return ""
        
    # 3. Urutkan hasil berdasarkan koordinat X paling kiri (box[0][0][0])
    # Ini menjamin pembacaan selalu runtut dari Kiri ke Kanan
    results_sorted = sorted(results, key=lambda x: x[0][0][0])
    
    text_list = []
    for res in results_sorted:
        box, text, confidence = res
        
        # Bersihkan teks per bagian menggunakan regex (Hanya A-Z dan 0-9)
        text_upper = text.upper()
        text_clean = re.sub(r'[^A-Z0-9]', '', text_upper)
        
        if text_clean:
            text_list.append(text_clean)
            
    # 4. Gabungkan dengan SPASI agar kode depan, angka, dan belakang tidak menempel acak
    final_text = " ".join(text_list)
    
    return final_text.strip()


def bacaSerial():
    if ser.in_waiting == 0:
        return None
    try:
        data = ser.readline().decode().strip()
        if data == "":
            return None
        print("RX :", data)
        return data
    except Exception as e:
        print("Serial Error :", e)
        return None
    
def deskew_plate(cropped):
    """Rotate plat agar lurus menggunakan contour + minAreaRect"""
    if cropped is None or cropped.size == 0:
        return None
    
    gray = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    
    # Threshold
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    
    # Cari contour
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    if not contours:
        return cropped  # kembalikan original kalau gagal
    
    # Ambil contour terbesar
    largest_contour = max(contours, key=cv2.contourArea)
    
    # Hitung kotak terkecil yang mengelilingi (untuk mendeteksi kemiringan)
    rect = cv2.minAreaRect(largest_contour)
    angle = rect[2]
    
    # Koreksi angle
    if angle < -45:
        angle += 90
    elif angle > 45:
        angle -= 90
    
    # Rotate gambar
    (h, w) = cropped.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(cropped, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    
    return rotated

def detekPlatA(cam, timeout=None):
    cap = cv2.VideoCapture(cam)
    if not cap.isOpened():
        print("Kamera tidak terbuka!")
        return None
    buffer_text.clear()
    last_text = ""
    frame_count = 0
    prev_time = time.time()
    start_time = time.time()
    while True:
        # timeout (opsional)
        if timeout is not None:
            if time.time() - start_time >= timeout:
                print("Timeout deteksi plat")
                cap.release()
                return None
        ret, frame = cap.read()
        #cv2.imshow("Webcam YOLOv8", frame)
    
    # WAJIB: Menunggu 1 milidetik, tekan 'q' untuk keluar
        #if cv2.waitKey(1) & 0xFF == ord('q'):
            #break
        if not ret:
            continue
        frame_count += 1
        fps = 1 / (time.time() - prev_time)
        prev_time = time.time()
        print(f"FPS : {int(fps)}")
        if frame_count % 5 != 0:
            continue
        results = model(frame)
        for result in results:
            for box in result.boxes:
                cls = int(box.cls[0])
                if model.names[cls] != "Plat":
                    continue
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                h = y2 - y1
                cropped = frame[
                    int(y1):int(y1 + (h/2)),
                    int(x1):int(x2)
                ]
                text = extract_text_from_image(cropped)
                if text == "":
                    continue
                print("OCR :", text)
                buffer_text.append(text)
                counter = Counter(buffer_text)
                plate, count = counter.most_common(1)[0]
                print(buffer_text)
                if count >= confirm_threshold and plate != last_text:
                    last_text = plate
                    cv2.imwrite("detected_plate.jpg", cropped)
                    cap.release()
                    return plate
    cap.release()
    return None

def detekPlatB(cam, timeout=None):
    cap = cv2.VideoCapture(cam)
    if not cap.isOpened():
        print("Kamera tidak terbuka!")
        return None
    
    # OPTIMASI 1: Batasi internal buffer OpenCV agar tidak menimbun frame lama
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    
    buffer_text.clear()
    last_text = ""
    frame_count = 0
    prev_time = time.time()
    start_time = time.time()
    
    while True:
        # Timeout (opsional)
        if timeout is not None and (time.time() - start_time >= timeout):
            print("Timeout deteksi plat")
            cap.release()
            return None

        # OPTIMASI 2: Buang frame lama di buffer jika pemrosesan sebelumnya lambat
        # Kita grab() beberapa kali untuk memastikan kita dapat frame paling "segar" (real-time)
        for _ in range(4):
            cap.grab()
            
        ret, frame = cap.retrieve() # Ambil frame terbaru setelah di-flush
        
        if not ret:
            continue
            
        frame_count += 1
        
        # Hitung FPS real-time
        current_time = time.time()
        fps = 1 / (current_time - prev_time)
        prev_time = current_time
        print(f"FPS Pemrosesan: {int(fps)}")
        
        # Skip frame untuk menghemat resource CPU/GPU Jetson
        if frame_count % 5 != 0:
            continue
            
        # OPTIMASI 3: Pastikan inference menggunakan GPU Jetson (verbose=False mengurangi print terminal)
        results = model(frame, verbose=False) 
        
        for result in results:
            for box in result.boxes:
                cls = int(box.cls[0])
                if model.names[cls] != "Plat":
                    continue
                    
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                h = y2 - y1
                
                # Slicing bounding box
                cropped = frame[int(y1):int(y1 + (h/1.65)), int(x1):int(x2)]
                
                # Cek apakah hasil crop valid / tidak kosong sebelum masuk ke OCR
                if cropped.size == 0:
                    continue
                    
                text = extract_text_from_image(cropped)
                if not text:
                    continue
                    
                print("OCR :", text)
                buffer_text.append(text)
                
                counter = Counter(buffer_text)
                plate, count = counter.most_common(1)[0]
                
                if count >= confirm_threshold and plate != last_text:
                    last_text = plate
                    # Simpan ke folder output Apache (Docker friendly)
                    cv2.imwrite("detected_plate.jpg", cropped) 
                    cap.release()
                    return plate
                    
    cap.release()
    return None

def detekPlat(cam, timeout=None):
    cap = cv2.VideoCapture(cam)
    if not cap.isOpened():
        print("Kamera tidak terbuka!")
        return None
   
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
   
    buffer_text.clear()
    last_text = ""
    frame_count = 0
    start_time = time.time()
   
    while True:
        if timeout is not None and (time.time() - start_time >= timeout):
            print("Timeout deteksi plat")
            break

        # Ambil frame terbaru
        for _ in range(4):
            cap.grab()
        ret, frame = cap.retrieve()
       
        if not ret:
            continue
           
        frame_count += 1
        if frame_count % 5 != 0:   # skip frame
            continue

        results = model(frame, verbose=False)
       
        for result in results:
            for box in result.boxes:
                cls = int(box.cls[0])
                if model.names[cls] != "Plat":
                    continue
                   
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                cropped = frame[y1:y2, x1:x2]
               
                if cropped.size == 0:
                    continue
                
                # ================== PIPELINE BARU ==================
                
                # Step 1: Deskew / Rotate agar lurus
                straightened = deskew_plate(cropped)
                
                if straightened is None:
                    continue
                
                # Step 2: Crop bagian atas (sekitar 60%)
                #h = straightened.shape[0]
                #cropped_plate = straightened[0:int(h * 0.62), :]   # 62% bagian atas
                h = straightened.shape[0]
                h, w = straightened.shape[:2]
                x_start = 7
                x_end   = w - 12
                y_start = 10
                y_end   = int(h * 0.58)   # 60% dari tinggi
                
                # Pastikan tidak keluar batas
                x_start = max(0, x_start)
                x_end   = min(w, x_end)
                y_start = max(0, y_start)
                y_end   = min(h, y_end)
                
                # Crop final
                cropped_plate = straightened[y_start:y_end, x_start:x_end]
                
                                
                # Step 3: OCR
                #text = extract_text_from_image(cropped_plate)
                text = extract_text_from_image(cropped_plate)
                
                if not text :# or len(text) < 5:
                    continue
                
                print("OCR :", text)
                buffer_text.append(text)
               
                counter = Counter(buffer_text)
                plate, count = counter.most_common(1)[0]
               
                if count >= confirm_threshold and plate != last_text:
                    last_text = plate
                    cv2.imwrite("detected_plate.jpg", cropped_plate)  # simpan yang sudah di-crop & di-rotate
                    cap.release()
                    return plate
                   
    cap.release()
    return None

    
def kirimA2(nopol):
    while True:
        kirimSer("A2", nopol)
        t0 = time.time()
        while time.time() - t0 < 2:
            data = bacaSerial()
            if data is None:
                continue

            if data == "A2":
                return
                
def tungguKeputusan():
    while True:
        data = bacaSerial()
        if data is None:
            continue

        if data == "A3":
            kirimSer("A3","OK")
            return "A3"
        elif data == "A4":
            kirimSer("A4","OK")
            return "A4"

def detekPelatMasuk():
    pr=True 
    while pr:
        print("Standby...")
        nopol = detekPlat(0)
        if nopol is None:
            continue
        kirimA2(nopol)
        hasil = tungguKeputusan()
        if hasil == "A3":
            print("OCR belum sesuai, ulangi deteksi...")
            continue
        if hasil == "A4":
            print("OCR disetujui")
            kirim_data_masuk(
               nopol,
               "detected_plate.jpg"
             )
            pr=False
            
def cekDatabase(nopol):
    hasil = kirim_data_keluar(nopol)
    if hasil:
        return True
    return False
    
def bacaQr(cam=2, timeout=None):
    kirimSer("B4","OK")
    cap = cv2.VideoCapture(cam)
    if not cap.isOpened():
        print("Kamera QR tidak terbuka")
        return 
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    start = time.time()
    retry = 0
    while True:
        # timeout opsional
        if timeout is not None:
            if time.time() - start >= timeout:
                print("Timeout baca QR")
                cap.release()
                return False
        ret, frame = cap.read()
        if not ret:
            continue
        cv2.imwrite("ScanQR.jpg", frame)
        qr_codes = decode(frame)
        if len(qr_codes) == 0:
            continue
        data = qr_codes[0].data.decode("utf-8")
        print("QR :", data)
        try:
            obj = json.loads(data)
            id_qr = obj["id"]
            print("ID :", id_qr)
            if kirim_data_qr(id_qr):
                cap.release()
                return True
            else:
                retry += 1
                print(f"QR tidak valid ({retry}/5)")
                if retry >= 5:
                    cap.release()
                    return False
        except Exception as e:
            print("Format QR salah :", e)
    
def prosesPlatKeluar():
    print("===== DETEKSI PLAT KELUAR =====")
    return bacaQr(1)


def main():
    print("=================================")
    print("System Ready")
    print("StandBy")
    print("=================================")
    
    while True:
        if not ser.in_waiting:
            time.sleep(0.1)
            continue

        data = ser.readline().decode().strip()

        print("Terima:", data)

    # ==================================
    # START DETEKSI
    # ==================================
        if data == "A1":

        # ACK A1
            #ser.write(b"A1\n")
            #data = {
              #  "kd":"A1",
              #  "ket":"OK"
			#		}
            #msg = json.dumps(data) + "\n"
            #ser.write(msg.encode())
            kirimSer("A1","OK")
        
            print("ACK A1 dikirim")
            detekPelatMasuk()
            #kirim_dan_tunggu_ack("A2")
            print("Kembali standby")
        elif data == "B1":
		# ACK A1
            #kirimSer("B1","OK")
            #ser.write(b"B1\n")

            print("ACK B1 dikirim")
            #b=detekPelatKeluar()
            if prosesPlatKeluar():
                kirim_dan_tunggu_ack("B2")
            else:
                kirim_dan_tunggu_ack("B3")            
#b="				
            #kirim_dan_tunggu_ack(b)
            print("Kembali standby")
            


if __name__ == "__main__":
    # main()
    try:
        main()

    except KeyboardInterrupt:

        pass

    finally:

      
        if ser.is_open:
            ser.close()

        print("Program berhenti")