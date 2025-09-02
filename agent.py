import configparser
import requests
import time
import subprocess
import base64
import sys
import os
from urllib3.exceptions import InsecureRequestWarning

# 禁用HTTPS证书警告
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

# 默认配置
DEFAULT_CONFIG = """
[Server]
# 控制端IP地址（必须修改为实际的控制端IP地址）
control_ip = 192.168.24.151
# 控制端端口
control_port = 443
# 是否使用HTTPS (true/false)
use_https = true
# 轮询间隔(秒)
interval = 5
# API密钥（与服务器端secret_key一致）
api_key = 123

[Security]
# 是否启用命令白名单 (true/false)
enable_whitelist = false
# 白名单命令，支持通配符，多个命令用逗号分隔
# 示例: allowed_commands = ipconfig*,dir*,echo
allowed_commands =
"""

class Agent:
    def __init__(self, config_file="agent.conf"):
        self.config_file = config_file
        self.config = configparser.ConfigParser()
        self.load_config()
        
    def load_config(self):
        """加载配置文件，如果不存在则创建默认配置"""
        if not os.path.exists(self.config_file):
            print(f"配置文件 {self.config_file} 不存在，创建默认配置文件...")
            with open(self.config_file, 'w', encoding='utf-8') as f:
                f.write(DEFAULT_CONFIG)
            print(f"已创建默认配置文件 {self.config_file}，请修改配置后重新运行")
            sys.exit(1)
            
        self.config.read(self.config_file, encoding='utf-8')
        
        # 检查必需的配置项
        required_options = {
            'Server': ['control_ip', 'control_port', 'use_https', 'interval', 'api_key'],
            'Security': ['enable_whitelist', 'allowed_commands']
        }
        
        for section, options in required_options.items():
            if not self.config.has_section(section):
                print(f"错误: 配置文件缺少 [{section}] 部分")
                sys.exit(1)
            for option in options:
                if not self.config.has_option(section, option):
                    print(f"错误: 配置文件 [{section}] 部分缺少 {option} 选项")
                    sys.exit(1)
        
        # 读取配置
        self.control_ip = self.config.get('Server', 'control_ip')
        self.control_port = self.config.getint('Server', 'control_port')
        self.use_https = self.config.getboolean('Server', 'use_https')
        self.interval = self.config.getint('Server', 'interval')
        self.api_key = self.config.get('Server', 'api_key')
        
        self.enable_whitelist = self.config.getboolean('Security', 'enable_whitelist')
        allowed_commands_str = self.config.get('Security', 'allowed_commands')
        self.allowed_commands = [cmd.strip() for cmd in allowed_commands_str.split(',')] if allowed_commands_str else []
        
        # 构建控制端URL
        protocol = "https" if self.use_https else "http"
        self.control_server = f"{protocol}://{self.control_ip}:{self.control_port}"
        
    def is_command_allowed(self, cmd):
        """检查命令是否在白名单中"""
        if not self.enable_whitelist:
            return True
            
        cmd = cmd.strip().lower()
        for allowed in self.allowed_commands:
            allowed = allowed.strip().lower()
            if allowed.endswith('*'):
                if cmd.startswith(allowed[:-1]):
                    return True
            elif cmd == allowed:
                return True
        return False
        
    def execute_command(self, cmd):
        """执行命令并返回结果"""
        try:
            # Windows环境下专门处理编码问题
            # 先尝试以chcp 65001 (UTF-8)方式执行命令
            full_cmd = f'chcp 65001 >nul && {cmd}'
            
            process = subprocess.Popen(
                full_cmd,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.PIPE,
                encoding='utf-8'  # 明确指定使用UTF-8编码
            )
            
            stdout, stderr = process.communicate(timeout=30)
            
            # 清理输出中的编码切换信息
            if stdout:
                lines = stdout.splitlines()
                # 移除可能的编码切换信息行
                cleaned_lines = [line for line in lines if 'Active code page' not in line]
                stdout = '\n'.join(cleaned_lines)
            
            result = stdout + stderr if stderr else stdout
            return result
        except subprocess.TimeoutExpired:
            return "命令执行超时"
        except FileNotFoundError:
            return "错误：找不到指定的命令或文件"
        except Exception as e:
            # 如果上面的方法失败，尝试传统方法
            try:
                process = subprocess.Popen(
                    cmd,
                    shell=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    stdin=subprocess.PIPE
                )
                
                stdout, stderr = process.communicate(timeout=30)
                
                # 尝试多种编码解码输出
                encodings = ['gbk', 'utf-8', 'gb2312']
                result = ""
                
                for encoding in encodings:
                    try:
                        out = stdout.decode(encoding) if isinstance(stdout, bytes) else stdout
                        err = stderr.decode(encoding) if isinstance(stderr, bytes) else stderr
                        result = out + (err if err else "")
                        break
                    except UnicodeDecodeError:
                        continue
                else:
                    # 如果所有编码都失败，使用UTF-8并忽略错误
                    out = stdout.decode('utf-8', errors='ignore') if isinstance(stdout, bytes) else stdout
                    err = stderr.decode('utf-8', errors='ignore') if isinstance(stderr, bytes) else stderr
                    result = out + (err if err else "")
                    
                return result
            except Exception as e2:
                return f"命令执行出错: {str(e2)}"
            
    def get_command(self):
        """从控制端获取命令"""
        try:
            url = f"{self.control_server}/command"
            headers = {
                "X-API-Key": self.api_key
            }
            response = requests.get(
                url,
                headers=headers,
                params={"key": self.api_key},
                verify=False,
                timeout=10
            )
            # 确保响应内容正确解码
            if response.status_code == 200:
                # 尝试以UTF-8解码
                try:
                    cmd = response.content.decode('utf-8').strip()
                except UnicodeDecodeError:
                    # 如果失败，尝试用latin1解码再重新编码
                    cmd = response.content.decode('latin1').encode('latin1').decode('utf-8').strip()
                if cmd:
                    return cmd
            return None
        except Exception as e:
            print(f"获取命令失败: {str(e)}")
            return None
            
    def send_result(self, result):
        """将结果发送回控制端"""
        try:
            url = f"{self.control_server}/result"
            headers = {
                "Content-Type": "text/plain",
                "X-API-Key": self.api_key
            }
            # Base64编码结果，确保传输时不出现编码问题
            encoded_result = base64.b64encode(result.encode('utf-8')).decode('utf-8')
            response = requests.post(
                url,
                headers=headers,
                data=encoded_result,
                verify=False,
                timeout=10
            )
            return response.text
        except Exception as e:
            print(f"发送结果失败: {str(e)}")
            return "发送失败"
            
    def run(self):
        """主循环"""
        print("=" * 40)
        print("          Agent 启动成功              ")
        print("=" * 40)
        print(f"控制端地址: {self.control_server}")
        print(f"轮询间隔:   {self.interval}秒")
        print(f"API验证:    已启用")
        print(f"HTTPS模式:  {'启用' if self.use_https else '禁用'}")
        print(f"命令白名单: {'启用' if self.enable_whitelist else '禁用'}")
        if self.enable_whitelist:
            print(f"允许命令:   {', '.join(self.allowed_commands)}")
        print("=" * 40)
        
        while True:
            print(f"\n----------------------------------------")
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 正在请求指令...")
            
            try:
                cmd = self.get_command()
                
                if cmd:
                    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 收到指令: {cmd}")
                    
                    # 检查命令是否允许执行
                    if self.is_command_allowed(cmd):
                        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 指令允许执行，正在执行...")
                        result = self.execute_command(cmd)
                    else:
                        result = f"错误：命令不被允许执行！允许的命令：{', '.join(self.allowed_commands)}"
                        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {result}")
                    
                    # 显示执行结果
                    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 执行结果:")
                    # 逐行打印结果，避免编码问题
                    for line in result.splitlines():
                        # 确保每行都能正确显示
                        try:
                            print(line)
                        except UnicodeEncodeError:
                            print(line.encode('utf-8', errors='ignore').decode('utf-8'))
                    
                    # 发送结果到控制端
                    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 正在发送结果...")
                    response = self.send_result(result)
                    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 发送状态: {response}")
                else:
                    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 未收到指令，等待{self.interval}秒...")
                    
            except KeyboardInterrupt:
                print("\n正在退出...")
                break
            except Exception as e:
                print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 错误: {str(e)}")
                
            # 等待下一次轮询
            time.sleep(self.interval)

if __name__ == "__main__":
    agent = Agent()
    agent.run()