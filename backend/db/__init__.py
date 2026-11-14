# db 包标识：使 `from db import seed` 可解析（B11 测试需导入 seed 做事实比对）。
# 不影响 `python db/seed.py` 直跑（脚本自身把 backend/ 注入 sys.path）。
