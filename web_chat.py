
from flask import Flask, render_template_string, request
from flask_socketio import SocketIO, emit
import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'rahasia_chat_123'
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode='threading',
    max_http_buffer_size=10 * 1024 * 1024
)

ROOM_PASSWORD = "12345"
CHAT_HISTORY = []       # Menyimpan 50 pesan/foto terakhir
ONLINE_USERS = {}       # Menyimpan {sid: nama_panggilan}

HTML_PAGE = """
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Chat Web Privat</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.7.2/socket.io.min.js"></script>
    <style>
        * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        body { margin: 0; background: #ECE5DD; display: flex; flex-direction: column; height: 100dvh; }
        header { background: #075E54; color: white; padding: 10px 16px; display: flex; justify-content: space-between; align-items: center; box-shadow: 0 2px 4px rgba(0,0,0,0.12); }
        .header-left { display: flex; flex-direction: column; gap: 2px; max-width: 72%; }
        #header-title { font-weight: bold; font-size: 16px; }
        #online-bar { font-size: 12px; color: #D1FAE5; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        #status-dot { font-size: 11px; background: rgba(255,255,255,0.2); padding: 4px 9px; border-radius: 12px; flex-shrink: 0; }
        #chat-box { flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
        .msg { max-width: 78%; padding: 8px 12px; border-radius: 12px; font-size: 15px; line-height: 1.4; word-wrap: break-word; box-shadow: 0 1px 1px rgba(0,0,0,0.08); }
        .me { align-self: flex-end; background: #DCF8C6; color: #111; border-bottom-right-radius: 2px; }
        .other { align-self: flex-start; background: #FFFFFF; color: #111; border-bottom-left-radius: 2px; }
        .sys { align-self: center; background: #E1F3FB; color: #555; font-size: 12px; padding: 4px 10px; border-radius: 8px; font-style: italic; }
        .sender { font-size: 11px; font-weight: bold; color: #075E54; margin-bottom: 4px; }
        .time { font-size: 10px; color: #777; text-align: right; margin-top: 4px; }
        .chat-img { max-width: 100%; max-height: 260px; border-radius: 8px; display: block; margin-top: 2px; cursor: pointer; }
        form#chat-form { display: none; padding: 8px; background: #F0F0F0; gap: 8px; align-items: center; }
        input[type="text"], input[type="password"] { flex: 1; padding: 10px 14px; border: 1px solid #CCC; border-radius: 24px; font-size: 15px; outline: none; }
        button { background: #075E54; color: white; border: none; padding: 10px 16px; border-radius: 24px; font-weight: bold; cursor: pointer; }
        #img-btn { background: #128C7E; padding: 10px 13px; font-size: 16px; border-radius: 50%; display: flex; align-items: center; justify-content: center; }
        #login-overlay { position: fixed; inset: 0; background: rgba(7, 94, 84, 0.95); display: flex; align-items: center; justify-content: center; padding: 20px; z-index: 10; }
        .login-card { background: white; padding: 24px; border-radius: 16px; width: 100%; max-width: 340px; display: flex; flex-direction: column; gap: 12px; }
        .login-card h2 { margin: 0 0 4px 0; color: #075E54; font-size: 20px; text-align: center; }
        .login-card input { border-radius: 10px; }
        #login-error { color: #DC2626; font-size: 13px; text-align: center; display: none; }
        #img-modal { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.88); z-index: 20; align-items: center; justify-content: center; padding: 16px; }
        #img-modal img { max-width: 100%; max-height: 100%; border-radius: 8px; }
    </style>
</head>
<body>
    <div id="login-overlay">
        <form class="login-card" id="login-form">
            <h2>Masuk Ruang Chat</h2>
            <input type="text" id="nick-input" placeholder="Nama panggilan Anda" required autocomplete="off">
            <input type="password" id="pass-input" placeholder="Password ruang chat" required>
            <div id="login-error">Password salah! Silakan coba lagi.</div>
            <button type="submit">Gabung Chat</button>
        </form>
    </div>

    <div id="img-modal" onclick="this.style.display='none'">
        <img id="modal-preview" src="" alt="Pratinjau Gambar">
    </div>

    <header>
        <div class="header-left">
            <span id="header-title">Chat Web Privat</span>
            <span id="online-bar">&#9679; 0 Online</span>
        </div>
        <span id="status-dot">Menghubungkan...</span>
    </header>
    <div id="chat-box"></div>
    <form id="chat-form">
        <input type="file" id="file-input" accept="image/*" style="display: none;">
        <button type="button" id="img-btn" title="Kirim Foto">&#128247;</button>
        <input type="text" id="msg-input" placeholder="Ketik pesan..." autocomplete="off">
        <button type="submit">Kirim</button>
    </form>

    <script>
        const socket = io({ transports: ['polling', 'websocket'] });
        let nick = "";
        let savedPassword = "";
        let isAuthenticated = false;

        const statusDot = document.getElementById("status-dot");
        const onlineBar = document.getElementById("online-bar");
        const loginOverlay = document.getElementById("login-overlay");
        const loginForm = document.getElementById("login-form");
        const loginError = document.getElementById("login-error");
        const chatBox = document.getElementById("chat-box");
        const chatForm = document.getElementById("chat-form");
        const input = document.getElementById("msg-input");
        const fileInput = document.getElementById("file-input");
        const imgBtn = document.getElementById("img-btn");

        socket.on("connect", () => {
            statusDot.textContent = "Terhubung";
            statusDot.style.background = "#16A34A";
            if (isAuthenticated && nick && savedPassword) {
                socket.emit("auth_join", { nick: nick, password: savedPassword, silent: true });
            }
        });

        socket.on("disconnect", () => {
            statusDot.textContent = "Terputus...";
            statusDot.style.background = "#DC2626";
        });

        socket.on("online_users", (users) => {
            if (!isAuthenticated) return;
            const count = users.length;
            const names = count > 0 ? users.join(", ") : "-";
            onlineBar.textContent = `● ${count} Online: ${names}`;
            onlineBar.title = names;
        });

        loginForm.addEventListener("submit", (e) => {
            e.preventDefault();
            nick = document.getElementById("nick-input").value.trim();
            savedPassword = document.getElementById("pass-input").value;
            if (!nick) return;
            socket.emit("auth_join", { nick: nick, password: savedPassword, silent: false });
        });

        socket.on("auth_result", (res) => {
            if (res.success) {
                isAuthenticated = true;
                loginOverlay.style.display = "none";
                chatForm.style.display = "flex";
                document.getElementById("header-title").textContent = "Chat - " + nick;
                chatBox.innerHTML = "";
                (res.history || []).forEach(addMessage);
                if (res.users) {
                    onlineBar.textContent = `● ${res.users.length} Online: ${res.users.join(", ")}`;
                }
                input.focus();
            } else {
                loginError.style.display = "block";
                document.getElementById("pass-input").value = "";
            }
        });

        function openPreview(src) {
            document.getElementById("modal-preview").src = src;
            document.getElementById("img-modal").style.display = "flex";
        }

        function addMessage(data) {
            if (!isAuthenticated) return;
            const div = document.createElement("div");
            if (data.type === "sys") {
                div.className = "sys";
                div.textContent = `${data.text} (${data.time})`;
            } else {
                const isMe = data.sender === nick;
                div.className = "msg " + (isMe ? "me" : "other");

                if (!isMe) {
                    const senderEl = document.createElement("div");
                    senderEl.className = "sender";
                    senderEl.textContent = data.sender;
                    div.appendChild(senderEl);
                }

                if (data.type === "image") {
                    const imgEl = document.createElement("img");
                    imgEl.className = "chat-img";
                    imgEl.src = data.image;
                    imgEl.onclick = () => openPreview(data.image);
                    div.appendChild(imgEl);
                } else {
                    const textEl = document.createElement("div");
                    textEl.textContent = data.text;
                    div.appendChild(textEl);
                }

                const timeEl = document.createElement("div");
                timeEl.className = "time";
                timeEl.textContent = data.time;
                div.appendChild(timeEl);
            }
            chatBox.appendChild(div);
            chatBox.scrollTop = chatBox.scrollHeight;
        }

        socket.on("message", addMessage);

        chatForm.addEventListener("submit", (e) => {
            e.preventDefault();
            const text = input.value.trim();
            if (!text) return;
            socket.emit("chat_message", { sender: nick, text: text, password: savedPassword });
            input.value = "";
        });

        imgBtn.addEventListener("click", () => fileInput.click());

        fileInput.addEventListener("change", (e) => {
            const file = e.target.files[0];
            if (!file) return;

            const reader = new FileReader();
            reader.onload = (event) => {
                const img = new Image();
                img.onload = () => {
                    const maxW = 800;
                    const scale = Math.min(1, maxW / img.width);
                    const canvas = document.createElement("canvas");
                    canvas.width = img.width * scale;
                    canvas.height = img.height * scale;

                    const ctx = canvas.getContext("2d");
                    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

                    const compressedDataUrl = canvas.toDataURL("image/jpeg", 0.75);
                    socket.emit("chat_image", {
                        sender: nick,
                        image: compressedDataUrl,
                        password: savedPassword
                    });
                };
                img.src = event.target.result;
            };
            reader.readAsDataURL(file);
            fileInput.value = "";
        });
    </script>
</body>
</html>
"""

def save_and_broadcast(payload):
    CHAT_HISTORY.append(payload)
    if len(CHAT_HISTORY) > 50:
        CHAT_HISTORY.pop(0)
    socketio.emit('message', payload)

def broadcast_online_users():
    # Hilangkan duplikat nama jika satu orang membuka 2 tab
    unique_users = list(dict.fromkeys(ONLINE_USERS.values()))
    socketio.emit('online_users', unique_users)

@app.route('/')
def index():
    return render_template_string(HTML_PAGE)

@socketio.on('auth_join')
def handle_auth_join(data):
    password = data.get('password', '')
    nick = data.get('nick', '').strip()
    silent = data.get('silent', False)

    if password == ROOM_PASSWORD and nick:
        ONLINE_USERS[request.sid] = nick
        unique_users = list(dict.fromkeys(ONLINE_USERS.values()))
        emit('auth_result', {'success': True, 'history': CHAT_HISTORY, 'users': unique_users})
        broadcast_online_users()
        if not silent:
            now = datetime.datetime.now().strftime('%H:%M')
            save_and_broadcast({'type': 'sys', 'text': f'{nick} bergabung ke chat', 'time': now})
    else:
        emit('auth_result', {'success': False})

@socketio.on('chat_message')
def handle_message(data):
    if data.get('password') != ROOM_PASSWORD:
        return
    now = datetime.datetime.now().strftime('%H:%M')
    save_and_broadcast({
        'type': 'chat',
        'sender': data['sender'],
        'text': data['text'],
        'time': now
    })

@socketio.on('chat_image')
def handle_image(data):
    if data.get('password') != ROOM_PASSWORD:
        return
    now = datetime.datetime.now().strftime('%H:%M')
    save_and_broadcast({
        'type': 'image',
        'sender': data['sender'],
        'image': data['image'],
        'time': now
    })

@socketio.on('disconnect')
def handle_disconnect():
    nick = ONLINE_USERS.pop(request.sid, None)
    if nick:
        broadcast_online_users()
        # Kirim notifikasi keluar hanya jika tidak ada sesi lain dengan nama sama
        if nick not in ONLINE_USERS.values():
            now = datetime.datetime.now().strftime('%H:%M')
            save_and_broadcast({'type': 'sys', 'text': f'{nick} keluar dari chat', 'time': now})

import os

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    socketio.run(app, host='0.0.0.0', port=port, allow_unsafe_werkzeug=True)
