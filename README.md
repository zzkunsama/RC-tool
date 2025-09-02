# 远程命令控制器

远程命令控制器是一个基于Python和Flask开发的远程命令执行系统，允许用户通过Web界面远程控制和执行命令。

## 系统架构

系统分为两个主要组件：

1. **App (控制端)** - Flask Web服务器，提供Web界面和API接口
2. **Agent (被控端)** - 在目标机器上运行的Python客户端，执行控制端下发的命令

## 工作原理

```
+----------------+            +----------------+            +----------------+
|                |  HTTP/HTTPS|                |  HTTP/HTTPS|                |
|   Web浏览器     |----------->|   控制端(App)   |<-----------|   被控端(Agent)  |
|                |            |                |            |                |
+----------------+            +----------------+            +----------------+
                                          |                         |
                                          |  执行命令并返回结果        |  执行命令
                                          |<------------------------|
                                          |
                                          |  下发命令
                                          |------------------------>|
```

1. 用户通过Web浏览器访问控制端的Web界面
2. 用户在Web界面中输入命令
3. 控制端将命令存储在内存中
4. 被控端定期轮询控制端获取命令
5. 被控端执行命令并将结果返回给控制端
6. 用户在Web界面中查看命令执行结果和历史记录

## 安装和配置

### 控制端 (App)

1. 安装依赖：
   ```bash
   pip install flask
   ```

2. 配置文件 (`app.conf`)：
   ```ini
   [Server]
   host = 0.0.0.0           # 监听地址
   port = 80                # HTTP端口
   debug = False            # 是否启用调试模式
   use_ssl = True           # 是否使用HTTPS
   ssl_port = 443           # HTTPS端口

   [SSL]
   cert_file = ssl/cert.pem # SSL证书路径
   key_file = ssl/key.pem   # SSL密钥路径

   [Security]
   secret_key = 123         # API密钥，用于身份验证

   [Logging]
   history_file = command_history.log # 命令历史记录文件
   ```

3. 生成SSL证书（如果启用HTTPS）：
   ```bash
   mkdir -p ssl
   openssl req -x509 -newkey rsa:4096 -nodes -out ssl/cert.pem -keyout ssl/key.pem -days 365
   ```

4. 运行控制端：
   ```bash
   python app.py
   ```

### 被控端 (Agent)

1. 配置文件 (`agent.conf`)：
   ```ini
   [Server]
   control_ip = 192.168.24.151  # 控制端IP地址
   control_port = 443           # 控制端端口
   use_https = true             # 是否使用HTTPS
   interval = 5                 # 轮询间隔(秒)
   api_key = 123                # API密钥，需与控制端一致

   [Security]
   enable_whitelist = false     # 是否启用命令白名单
   allowed_commands =           # 白名单命令，支持通配符
   ```

2. 运行被控端：
   ```bash
   python agent.py
   ```

## 使用方法

### Web界面控制

1. 在浏览器中访问控制端地址（例如：https://your-server-ip）
2. 在左侧"命令输入"区域输入要执行的命令
3. 点击"发送命令"按钮
4. 在中间"实时输出"区域查看命令执行状态
5. 在右侧"历史记录"区域查看历史命令和结果

### API接口控制

控制端提供以下API接口：

- `GET /command?key=<api_key>` - 被控端获取命令
- `POST /result?key=<api_key>` - 被控端返回执行结果
- `GET /set_cmd/<command>?key=<api_key>` - 直接设置命令
- `GET /history?key=<api_key>` - 获取命令历史记录

## 平台差异

### Windows平台

Windows版本的Agent特别优化了命令执行和编码处理：

1. 自动处理中文编码问题，使用GBK和UTF-8双重编码支持
2. 支持PowerShell和CMD命令
3. 自动切换代码页以确保输出正确显示
4. 配置文件示例：
   ```ini
   [Security]
   # Windows平台推荐使用如下白名单配置
   enable_whitelist = true
   allowed_commands = ipconfig*,dir*,echo,Get-*,Set-*
   ```

### Linux平台

Linux版本的Agent专注于稳定性和资源效率：

1. 使用标准的shell命令执行
2. 支持所有标准Unix/Linux命令
3. 资源占用更少，适合服务器环境
4. 配置文件示例：
   ```ini
   [Security]
   # Linux平台推荐使用如下白名单配置
   enable_whitelist = true
   allowed_commands = ls*,pwd*,cat*,echo*,ps*,df*
   ```

## 安全特性

1. **API密钥验证** - 所有接口都需要提供正确的API密钥
2. **命令白名单** - 可配置允许执行的命令列表，支持通配符
3. **HTTPS支持** - 通过SSL/TLS加密通信
4. **日志记录** - 记录所有命令执行历史，便于审计

## 部署建议

### 控制端部署

1. **生产环境**建议使用Nginx或Apache作为反向代理
2. 使用有效的SSL证书而非自签名证书
3. 配置防火墙仅允许必要的端口访问
4. 定期备份日志文件

### 被控端部署

1. **Windows平台**可以将Agent打包为exe文件以便部署
2. **Linux平台**可以使用systemd服务管理Agent进程
3. 建议在内网环境中使用，避免暴露在公网
4. 定期更新API密钥以确保安全

## 故障排除

1. **连接问题**：
   - 检查控制端IP地址和端口配置
   - 确保防火墙允许相应端口通信
   - 验证API密钥是否正确

2. **命令执行问题**：
   - 检查命令白名单配置
   - 查看日志文件了解详细错误信息
   - 确认被控端有执行相应命令的权限

3. **编码问题**：
   - Windows平台确保使用正确的代码页
   - Linux平台检查locale设置