"""
为整个工程提供统一的绝对路径（P0：委托 settings.paths，不再自行拼路径）。

保留 get_project_root / get_abs_path 两个对外 API 不变，内部口径统一到
settings.backend_dir，避免与 settings 形成第二套路径锚定规则。
"""
import os

from settings.paths import resolve


def get_project_root() -> str:
    """返回后端根 backend/ 的绝对路径（与 settings.backend_dir 一致）。"""
    from settings import backend_dir
    return str(backend_dir)


def get_abs_path(relative_path: str) -> str:
    """把相对路径锚定到 backend/；绝对路径原样返回。"""
    return str(resolve(relative_path))

if __name__ == '__main__':

    print(get_abs_path("prompts/report_prompt.txt"))
    # print(Path(__file__).parent.parent)
    # print(os.path.dirname(__file__))
    
