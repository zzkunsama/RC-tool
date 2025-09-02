#!/bin/bash
set -euo pipefail  # 严格模式：遇到错误、未定义变量立即退出

# -------------------------- 基础配置 --------------------------
CONFIG_FILE="agent.conf"  # 配置文件路径（需与脚本同目录）
CURL_TIMEOUT=10           # curl请求超时时间（秒）

# -------------------------- 工具函数 --------------------------
# 读取ini配置文件：read_config "section" "key"
read_config() {
    local section="$1"
    local key="$2"
    # 解析ini格式：忽略注释、空格，提取key对应的value
    awk -F '=' \
        -v section="$section" -v key="$key" \
        '
        /^[[:space:]]*#/{next}  # 跳过注释行
        /^\[.*\]/{
            current_section = substr($0, 2, length($0)-2)
            next
        }
        current_section == section && $1 ~ "^[[:space:]]*" key "[[:space:]]*$"{
            gsub(/^[[:space:]]+|[[:space:]]+$/, "", $2)  # 去除value前后空格
            print $2
            exit
        }
        ' "$CONFIG_FILE"
}

# 检查配置参数有效性
check_config() {
    local missing_params=()
    local invalid_params=()

    # 1. 检查必填参数是否缺失
    [ -z "$CONTROL_IP" ] && missing_params+=("control_ip")
    [ -z "$CONTROL_PORT" ] && missing_params+=("control_port")
    [ -z "$USE_HTTPS" ] && missing_params+=("use_https")
    [ -z "$INTERVAL" ] && missing_params+=("interval")
    [ -z "$API_KEY" ] && missing_params+=("api_key")
    [ -z "$ENABLE_WHITELIST" ] && missing_params+=("enable_whitelist")

    # 2. 检查参数格式是否合法
    # 端口必须是数字（1-65535）
    if ! [[ "$CONTROL_PORT" =~ ^[1-9][0-9]{0,4}$ ]] || [ "$CONTROL_PORT" -gt 65535 ]; then
        invalid_params+=("control_port（需为1-65535的数字）")
    fi
    # 轮询间隔必须是正整数
    if ! [[ "$INTERVAL" =~ ^[1-9][0-9]*$ ]]; then
        invalid_params+=("interval（需为正整数）")
    fi
    # 布尔值必须是true/false（小写）
    if [ "$USE_HTTPS" != "true" ] && [ "$USE_HTTPS" != "false" ]; then
        invalid_params+=("use_https（仅支持true/false）")
    fi
    if [ "$ENABLE_WHITELIST" != "true" ] && [ "$ENABLE_WHITELIST" != "false" ]; then
        invalid_params+=("enable_whitelist（仅支持true/false）")
    fi
    # 启用白名单时，allowed_commands不可为空
    if [ "$ENABLE_WHITELIST" = "true" ] && [ -z "$ALLOWED_COMMANDS_STR" ]; then
        invalid_params+=("allowed_commands（启用白名单后不可为空）")
    fi

    # 3. 输出错误提示并退出
    if [ ${#missing_params[@]} -gt 0 ]; then
        echo -e "\033[31m错误：配置文件缺失以下必填参数：${missing_params[*]}\033[0m"
        exit 1
    fi
    if [ ${#invalid_params[@]} -gt 0 ]; then
        echo -e "\033[31m错误：以下参数格式无效：${invalid_params[*]}\033[0m"
        exit 1
    fi
}

# 检查命令是否在白名单中
is_command_allowed() {
    local cmd="$1"
    # 移除命令中的引号（防止注入）
    cmd=$(echo "$cmd" | tr -d "'\"")

    # 未启用白名单：直接允许
    if [ "$ENABLE_WHITELIST" != "true" ]; then
        return 0
    fi

    # 匹配白名单（支持通配符）
    for allowed in "${ALLOWED_COMMANDS[@]}"; do
        if [[ "$cmd" == $allowed ]]; then
            return 0  # 允许执行
        fi
    done
    return 1  # 禁止执行
}

# -------------------------- 主逻辑 --------------------------
# 1. 检查配置文件是否存在
if [ ! -f "$CONFIG_FILE" ]; then
    echo -e "\033[31m错误：配置文件 '$CONFIG_FILE' 不存在（需与脚本同目录）\033[0m"
    exit 1
fi

# 2. 读取配置参数
CONTROL_IP=$(read_config "Server" "control_ip")
CONTROL_PORT=$(read_config "Server" "control_port")
USE_HTTPS=$(read_config "Server" "use_https")
INTERVAL=$(read_config "Server" "interval")
API_KEY=$(read_config "Server" "api_key")
ENABLE_WHITELIST=$(read_config "Security" "enable_whitelist")
ALLOWED_COMMANDS_STR=$(read_config "Security" "allowed_commands")

# 添加调试信息
echo "DEBUG: CONTROL_IP=$CONTROL_IP"
echo "DEBUG: CONTROL_PORT=$CONTROL_PORT"
echo "DEBUG: USE_HTTPS=$USE_HTTPS"
echo "DEBUG: INTERVAL=$INTERVAL"
echo "DEBUG: API_KEY=$API_KEY"
echo "DEBUG: ENABLE_WHITELIST=$ENABLE_WHITELIST"
echo "DEBUG: ALLOWED_COMMANDS_STR=$ALLOWED_COMMANDS_STR"

# 3. 验证配置有效性
check_config

# 4. 构建控制端URL和curl参数
if [ "$USE_HTTPS" = "true" ]; then
    CONTROL_SERVER="https://$CONTROL_IP:$CONTROL_PORT"
    CURL_SSL_OPTION="-k"  # 忽略自签名证书验证（测试环境用）
else
    CONTROL_SERVER="http://$CONTROL_IP:$CONTROL_PORT"
    CURL_SSL_OPTION=""
fi

# 5. 转换白名单为数组（处理逗号分隔）
IFS=',' read -ra ALLOWED_COMMANDS <<< "$ALLOWED_COMMANDS_STR"

# -------------------------- 启动信息 --------------------------
echo -e "\033[32m======================================\033[0m"
echo -e "\033[32m          Agent 启动成功              \033[0m"
echo -e "\033[32m======================================\033[0m"
echo -e "控制端地址：\033[33m$CONTROL_SERVER\033[0m"
echo -e "轮询间隔：  \033[33m$INTERVAL秒\033[0m"
echo -e "API验证：   \033[33m已启用\033[0m"
echo -e "HTTPS模式： \033[33m$( [ "$USE_HTTPS" = "true" ] && echo "启用" || echo "禁用" )\033[0m"
echo -e "命令白名单：\033[33m$( [ "$ENABLE_WHITELIST" = "true" ] && echo "启用" || echo "禁用" )\033[0m"
if [ "$ENABLE_WHITELIST" = "true" ]; then
    echo -e "允许命令：  \033[33m$(IFS=,; echo "${ALLOWED_COMMANDS[*]}")\033[0m"
fi
echo -e "\033[32m======================================\033[0m"

# -------------------------- 轮询执行指令 --------------------------
while true; do
    echo -e "\n----------------------------------------"
    echo -e "[$(date +"%Y-%m-%d %H:%M:%S")] \033[34m正在请求指令...\033[0m"

    # 1. 从控制端获取指令（带API密钥验证）
    cmd=""
    cmd=$(curl -s $CURL_SSL_OPTION --connect-timeout "$CURL_TIMEOUT" \
        "$CONTROL_SERVER/command?key=$API_KEY" 2>/dev/null) || true

    # 添加调试信息
    echo "DEBUG: 收到的指令='$cmd'"

    # 2. 若有指令，执行并返回结果
    if [ -n "$cmd" ]; then
        echo -e "[$(date +"%Y-%m-%d %H:%M:%S")] \033[34m收到指令：\033[33m$cmd\033[0m"

        # 检查命令是否允许执行
        if is_command_allowed "$cmd"; then
            echo -e "[$(date +"%Y-%m-%d %H:%M:%S")] \033[32m指令允许执行，正在执行...\033[0m"
            # 使用超时机制执行命令，避免长时间阻塞
            if timeout 30s bash -c "$cmd" 2>&1 > /tmp/cmd_output.txt; then
                result=$(cat /tmp/cmd_output.txt)
            else
                result="命令执行超时或出错"
            fi
            rm -f /tmp/cmd_output.txt
        else
            result="错误：命令不被允许执行！允许的命令：$(IFS=,; echo "${ALLOWED_COMMANDS[*]}")"
            echo -e "[$(date +"%Y-%m-%d %H:%M:%S")] \033[31m$result\033[0m"
        fi

        # 3. 显示执行结果
        echo -e "[$(date +"%Y-%m-%d %H:%M:%S")] \033[34m执行结果：\033[0m"
        echo -e "$result"

        # 4. Base64编码结果（避免特殊字符问题）
        encoded_result=$(echo -n "$result" | base64 -w 0)

        # 5. 发送结果到控制端（带API密钥验证）
        echo -e "[$(date +"%Y-%m-%d %H:%M:%S")] \033[34m正在发送结果...\033[0m"
        curl_response=$(curl -s $CURL_SSL_OPTION -X POST \
            -H "Content-Type: text/plain" \
            -H "X-API-Key: $API_KEY" \
            -d "$encoded_result" \
            --connect-timeout "$CURL_TIMEOUT" \
            "$CONTROL_SERVER/result" 2>/dev/null || echo "发送失败")
        echo -e "[$(date +"%Y-%m-%d %H:%M:%S")] \033[34m发送状态：\033[33m$curl_response\033[0m"
    else
        echo -e "[$(date +"%Y-%m-%d %H:%M:%S")] \033[34m未收到指令，等待$INTERVAL秒...\033[0m"
    fi

    # 等待下一次轮询
    sleep "$INTERVAL"
done

