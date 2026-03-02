import os
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def get_proxy_url(proxy_config: dict) -> str:
    """
    根据代理配置生成代理URL
    
    Args:
        proxy_config: 代理配置字典，包含host、port、username、password等键
        
    Returns:
        完整的代理URL字符串，如 "http://username:password@host:port"，如果配置不完整则返回空字符串
    """
    proxy_host = proxy_config.get("host", "")
    proxy_port = proxy_config.get("port", "")
    proxy_open = proxy_config.get("open", False)

    if not proxy_host or not proxy_port or not proxy_open:
        return ""
    
    proxy_username = proxy_config.get("username", "")
    proxy_password = proxy_config.get("password", "")
    
    if proxy_username and proxy_password:
        return f"http://{proxy_username}:{proxy_password}@{proxy_host}:{proxy_port}"
    else:
        return f"http://{proxy_host}:{proxy_port}"

def set_proxy(proxy_config: dict):
    """
    设置系统环境变量代理
    
    Args:
        proxy_config: 代理配置字典
    """
    proxy_url = get_proxy_url(proxy_config)
    if proxy_url:
        os.environ["HTTP_PROXY"] = proxy_url
        os.environ["HTTPS_PROXY"] = proxy_url
        os.environ["wss_proxy"] = proxy_url
        logger.info(f"已设置代理: {proxy_url}")

def clear_proxy():
    """
    清除系统环境变量代理
    """
    for proxy_env in ["HTTP_PROXY", "HTTPS_PROXY", "wss_proxy"]:
        if proxy_env in os.environ:
            del os.environ[proxy_env]
    logger.info("已清除代理设置")

class ProxyContext:
    """
    代理上下文管理器，用于自动设置和清除代理
    """
    def __init__(self, proxy_config: dict):
        self.proxy_config = proxy_config
    
    def __enter__(self):
        set_proxy(self.proxy_config)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        clear_proxy()

# 提供一个便捷的上下文管理器函数
def proxy_context(proxy_config: dict):
    """
    便捷的代理上下文管理器函数
    
    Args:
        proxy_config: 代理配置字典
        
    Returns:
        ProxyContext实例
    """
    return ProxyContext(proxy_config)