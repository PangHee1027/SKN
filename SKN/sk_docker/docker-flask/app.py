from flask import Flask, jsonify
import socket

app = Flask(__name__)

@app.route('/')
def home():
    return f"<h1>SK네트웍스 Family AI 캠프 - Docker 실습</h1><p>컨테이너 호스트명: {socket.gethostname()}</p>"

@app.route('/health')
def health():
    return jsonify(status="healthy", container_id=socket.gethostname())

if __name__ == '__main__':
    # 컨테이너 외부 접근을 위해 0.0.0.0 바인딩 필수
    app.run(host='0.0.0.0', port=5000)