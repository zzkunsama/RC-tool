from flask import Flask, request, abort
import base64
import datetime
import os
import configparser

# 初始化配置解析器
config = configparser.ConfigParser()
# 读取配置文件，如果不存在则创建默认配置
if not os.path.exists('app.conf'):
    # 创建默认配置文件
    with open('app.conf', 'w') as f:
        f.write("""[Server]
host = 0.0.0.0
port = 80
debug = False
use_ssl = True
ssl_port = 443

[SSL]
cert_file = ssl/cert.pem
key_file = ssl/key.pem

[Security]
secret_key = 123

[Logging]
history_file = command_history.log
""")
# 读取配置
config.read('app.conf')

app = Flask(__name__)

# 从配置文件获取参数
SECRET_KEY = config.get('Security', 'secret_key')
HISTORY_FILE = config.get('Logging', 'history_file')
SERVER_HOST = config.get('Server', 'host')
SERVER_PORT = config.getint('Server', 'port')
SERVER_DEBUG = config.getboolean('Server', 'debug')
USE_SSL = config.getboolean('Server', 'use_ssl')
SSL_PORT = config.getint('Server', 'ssl_port')
SSL_CERT_FILE = config.get('SSL', 'cert_file')
SSL_KEY_FILE = config.get('SSL', 'key_file')

current_command = ""
command_history = []


# 添加静态文件处理函数
def get_content_type(file_path):
    """根据文件扩展名返回Content-Type"""
    content_types = {
        '.html': 'text/html',
        '.css': 'text/css',
        '.js': 'application/javascript',
        '.json': 'application/json',
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.gif': 'image/gif',
        '.ico': 'image/x-icon',
        '.svg': 'image/svg+xml',
        '.woff': 'font/woff',
        '.woff2': 'font/woff2',
        '.ttf': 'font/ttf',
        '.eot': 'application/vnd.ms-fontobject'
    }
    
    _, ext = os.path.splitext(file_path)
    return content_types.get(ext.lower(), 'application/octet-stream')


# 添加根路由提供index.html
@app.route('/')
def index():
    if os.path.exists('index.html'):
        with open('index.html', 'r', encoding='utf-8') as f:
            content = f.read()
        return content
    else:
        return "Welcome to the Remote Command Controller Server!", 200


# 添加静态文件路由
@app.route('/<path:filename>')
def static_files(filename):
    # 清理路径，防止目录遍历攻击
    requested_path = filename.replace('../', '').replace('..\\', '')
    
    # 检查文件是否存在且不是目录
    if os.path.exists(requested_path) and not os.path.isdir(requested_path):
        # 根据文件扩展名设置正确的Content-Type
        content_type = get_content_type(requested_path)
        
        try:
            # 对于文本文件使用utf-8编码
            if content_type.startswith(('text/', 'application/json', 'application/javascript')):
                with open(requested_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                return content, 200, {'Content-Type': content_type + '; charset=utf-8'}
            # 对于二进制文件
            else:
                with open(requested_path, 'rb') as f:
                    content = f.read()
                return content, 200, {'Content-Type': content_type}
        except Exception as e:
            print(f"读取文件出错 {requested_path}: {e}")
            return "Internal Server Error", 500
    else:
        return "File Not Found", 404


# 密钥验证装饰器
def require_key(f):
    def wrapper(*args, **kwargs):
        # 从请求头或URL参数获取密钥
        key = request.headers.get('X-API-Key') or request.args.get('key')

        # 验证密钥
        if not key or key != SECRET_KEY:
            # 记录未授权访问尝试
            record = "未授权访问尝试 from {}".format(request.remote_addr)
            print(record)
            save_to_file(record)
            abort(403)  # 拒绝访问

        return f(*args, **kwargs)

    wrapper.__name__ = f.__name__
    return wrapper


# 添加日志过滤变量，用于跟踪最近访问的路径
recent_requests = {}


def should_log_request(path):
    """判断是否应该记录该请求到日志"""
    current_time = datetime.datetime.now()
    
    # 对于历史记录和命令获取等频繁轮询的请求，限制日志记录频率
    if path.startswith('/history') or path.startswith('/command'):
        if path in recent_requests:
            # 如果距离上次记录不到1秒，则不记录
            if (current_time - recent_requests[path]).total_seconds() < 1:
                return False
                
    # 更新最近访问时间
    recent_requests[path] = current_time
    return True


def save_to_file(record):
    log_dir = os.path.dirname(HISTORY_FILE)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir)

    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        f.write(f"[{timestamp}] {record}\n")
        f.write("-" * 60 + "\n")


# 接口1：源机获取指令（需要验证）
@app.route('/command', methods=['GET'])
@require_key
def get_command():
    global current_command, command_history
    # 记录请求（受频率限制）
    if should_log_request(request.path):
        print(f"处理指令获取请求: {request.remote_addr}")
    
    cmd = current_command
    if cmd:
        record = f"已发送指令: {cmd}"
        command_history.append(record)
        save_to_file(record)
        current_command = ""
    return cmd


# 接口2：源机返回执行结果（需要验证）
@app.route('/result', methods=['POST'])
@require_key
def receive_result():
    global command_history
    # 记录请求
    print(f"接收到来自 {request.remote_addr} 的执行结果")
    
    try:
        encoded_result = request.data.decode('utf-8')
        decoded_result = base64.b64decode(encoded_result).decode('utf-8', errors='replace')

        print(f"\n{'=' * 50}")
        print(f"源机执行结果:\n{decoded_result}")
        print(f"{'=' * 50}\n")

        record = f"执行结果:\n{decoded_result}"
        command_history.append(record)
        save_to_file(record)

        return "ok"
    except Exception as e:
        error_msg = f"处理结果时出错: {str(e)}"
        print(error_msg)
        command_history.append(error_msg)
        save_to_file(error_msg)
        return "error"


# 接口3：控制端设置指令（需要验证）
@app.route('/set_cmd/<path:cmd>', methods=['GET'])
@require_key
def set_command(cmd):
    global current_command
    current_command = cmd
    record = f"已设置新指令: {cmd}"
    print(record)
    save_to_file(record)
    return f"指令已设置: {cmd}"


# 接口4：查看历史记录（需要验证）
@app.route('/history', methods=['GET'])
@require_key
def get_history():
    # 记录请求（受频率限制）
    if should_log_request(request.path):
        print(f"处理历史记录请求: {request.remote_addr}")
    
    file_content = ""
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            file_content = f.read()
    combined = file_content + "\n".join(command_history)
    return "<pre>" + combined + "</pre>"


if __name__ == '__main__':
    # 配置SSL上下文（如果启用）
    ssl_context = None
    port = SERVER_PORT

    if USE_SSL:
        import ssl

        # 确保SSL目录存在
        ssl_dir = os.path.dirname(SSL_CERT_FILE)
        if ssl_dir and not os.path.exists(ssl_dir):
            os.makedirs(ssl_dir)

        # 检查证书文件是否存在，如果不存在则提示生成
        if not os.path.exists(SSL_CERT_FILE) or not os.path.exists(SSL_KEY_FILE):
            print("SSL证书文件不存在，正在提示生成方法...")
            print("请执行以下命令生成证书：")
            print(f"mkdir -p {ssl_dir}")
            print(f"openssl req -x509 -newkey rsa:4096 -nodes -out {SSL_CERT_FILE} -keyout {SSL_KEY_FILE} -days 365")
            exit(1)

        # 加载SSL证书
        ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_context.load_cert_chain(certfile=SSL_CERT_FILE, keyfile=SSL_KEY_FILE)
        port = SSL_PORT  # 使用SSL端口

    # 启动服务
    app.run(
        host=SERVER_HOST,
        port=port,
        ssl_context=ssl_context,
        debug=SERVER_DEBUG
    )

# 使用方法（以https为例子）：
# 访问：https://控制端IP/set_cmd/指令内容?key=你的密钥
# curl "https://控制端IP/set_cmd/指令内容?key=你的密钥"

# # 创建ssl证书存放目录
# mkdir -p ssl
# # 生成ssl私钥和证书（一路按回车即可）
# openssl req -x509 -newkey rsa:4096 -nodes -out ssl/cert.pem -keyout ssl/key.pem -days 365