"""
SSL 修补模块 - 解决 Windows 证书存储加载失败的问题
在需要导入 langchain/transformers 等库之前 import 此模块即可
"""
import ssl
import certifi

ssl.SSLContext._load_windows_store_certs = lambda self, storename, purpose: None
_original_create_default_context = ssl.create_default_context

def _patched_create_default_context(*args, **kwargs):
    ctx = _original_create_default_context(*args, **kwargs)
    ctx.load_verify_locations(certifi.where())
    return ctx

ssl.create_default_context = _patched_create_default_context
