"""基于 Linux Landlock ABI v4 的进程级沙箱（纯 ctypes，无第三方依赖）。

用途：把工作流脚本节点 fork 出的子进程关进笼子——
  * 文件系统：沙箱内一切"写/删/建/改"默认全部拒绝，仅唯一 scratch 目录可写；
    读与执行不管控（保证 import/系统命令正常，防读凭据交给部署层文件权限）。
    因为 Landlock 拦截的是 syscall 本身，脚本无论用 os.remove、subprocess 调 rm
    还是 C 扩展，删除动作一律被拒，AST/关键字绕过在这里不成立。
  * 网络：默认拒绝所有 TCP bind/connect（ABI v4 新增能力），需要联网的节点
    通过 allow_net=True 显式放行（此时不启用网络限制）。

Landlock 是"拒绝优先"的安全模型：ruleset 声明要管控的访问类型，未显式
允许的访问一律拒绝；restrict_self 后不可撤销，且自动作用于所有子进程。

为什么不用 sandlock：其硬性要求 Landlock ABI >= 6，而生产容器内核
（Ubuntu 6.8 / Landlock ABI v4）低于门槛。本模块只用 v4 稳定 ABI：
  - landlock_create_ruleset = 444, landlock_add_rule = 445, landlock_restrict_self = 446
  - handled_access_net 与 LANDLOCK_ACCESS_NET_{BIND,CONNECT}_TCP 在 v4 可用

两阶段设计（规避多线程 fork 死锁）：
  prepare_ruleset() 在父进程创建并配置 ruleset，返回一个 fd；
  apply_ruleset(fd) 作为 Popen(preexec_fn=...) 在 fork 后的子进程里只做
  一次 restrict_self syscall，不触碰任何 Python 锁。

兼容性：非 Linux / 内核不支持时 `available()` 返回 False，调用方应
fail-closed（拒绝执行不可信脚本），而不是静默降级为无沙箱执行。
"""
from __future__ import annotations

import ctypes
import os
import platform
import resource

# ---- 通用 syscall 常量 ----
# prctl 的 syscall 号随架构不同；Landlock 三兄弟一致，故单独区分。
_PR_SET_NO_NEW_PRIVS = 38
_SYS_PRCTL = 157 if platform.machine() in ("x86_64", "amd64") else 167  # aarch64

# ---- Landlock UAPI 常量（x86_64 / aarch64 syscall 号一致）----
_SYS_CREATE_RULESET = 444
_SYS_ADD_RULE = 445
_SYS_RESTRICT_SELF = 446
_CREATE_RULESET_VERSION = 1 << 0
_RULE_PATH_BENEATH = 1

# 文件系统访问位（Landlock ABI v1/v3）
_FS_WRITE_FILE = 1 << 1
_FS_REMOVE_DIR = 1 << 4
_FS_REMOVE_FILE = 1 << 5
_FS_MAKE_DIR = 1 << 7
_FS_MAKE_REG = 1 << 8
_FS_MAKE_SOCK = 1 << 9
_FS_MAKE_FIFO = 1 << 10
_FS_MAKE_SYM = 1 << 12
_FS_TRUNCATE = 1 << 14  # ABI v3
_FS_REFER = 1 << 13     # ABI v3

# 网络访问位（Landlock ABI v4）
_NET_BIND_TCP = 1 << 0
_NET_CONNECT_TCP = 1 << 1

# 只管控"写/删/建/改"这一类会破坏文件系统的访问；不管控 READ 与 EXECUTE。
#
# 为什么不管 READ/EXECUTE：
#  1) Landlock 拦截的是文件访问 syscall 本身，与发起"代码"无关——无论脚本用
#     os.remove、subprocess 调 rm、还是 C 扩展，最终都是 unlink/open(O_WRONLY)，
#     一律被拒，因此 AST/关键字绕过在这里不成立。管控写删即可命中核心目标。
#  2) 不管 READ 保证 import、读模板、读配置正常，业务零破坏；防读凭据由部署层
#     的文件权限/只读挂载负责（见知识文档）。
#  3) 不管 EXECUTE 保证脚本仍可调用系统命令（业务脚本确实需要）。
#
# 后果：唯一可写区之外（默认 scratch 目录），一切写/删/建/截断都被拒绝。
_HANDLED_FS = (
    _FS_WRITE_FILE | _FS_REMOVE_DIR | _FS_REMOVE_FILE | _FS_MAKE_DIR
    | _FS_MAKE_REG | _FS_MAKE_SOCK | _FS_MAKE_FIFO | _FS_MAKE_SYM
    | _FS_TRUNCATE | _FS_REFER
)
_HANDLED_NET = _NET_BIND_TCP | _NET_CONNECT_TCP

# 打开目录 fd 的标志：O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW
_O_RDONLY = 0
_O_CLOEXEC = 0o2000000
_O_DIRECTORY = 0o200000
_O_NOFOLLOW = 0o400000
_OPEN_FLAGS = _O_RDONLY | _O_CLOEXEC | _O_DIRECTORY | _O_NOFOLLOW


class _RulesetAttr(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64),
                ("handled_access_net", ctypes.c_uint64)]


class _PathBeneathAttr(ctypes.Structure):
    # 内核 UAPI 定义为 __attribute__((packed))：__u64 allowed_access; __s32 parent_fd;
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("allowed_access", ctypes.c_uint64),
                ("parent_fd", ctypes.c_int32)]


# 模块级缓存：CDLL 在父进程 import 时加载，fork 后子进程直接复用，
# 避免 preexec_fn 里重复加载动态库带来的潜在锁风险。
_LIBC = ctypes.CDLL(None, use_errno=True)
_LIBC.syscall.restype = ctypes.c_long


def _libc():
    return _LIBC


def _set_no_new_privs(libc) -> bool:
    """设置 PR_SET_NO_NEW_PRIVS，成功返回 True，失败返回 False（errno 可读）。

    优先用 glibc 的 prctl 符号（正确的 argtypes：option 为 int，arg2~arg5 为
    unsigned long）；某些精简 libc 无该符号时回退到 syscall，但必须用 c_ulong
    传满 5 个参数——之前用 c_int 且只传 4 个参数导致 EINVAL。
    """
    try:
        prctl = libc.prctl
    except AttributeError:
        prctl = None
    if prctl is not None:
        prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong,
                          ctypes.c_ulong, ctypes.c_ulong]
        prctl.restype = ctypes.c_int
        return prctl(_PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) == 0

    libc.syscall.restype = ctypes.c_long
    rc = libc.syscall(
        ctypes.c_long(_SYS_PRCTL),
        ctypes.c_ulong(_PR_SET_NO_NEW_PRIVS), ctypes.c_ulong(1),
        ctypes.c_ulong(0), ctypes.c_ulong(0), ctypes.c_ulong(0),
    )
    return rc == 0


def abi_version() -> int:
    """查询内核支持的最高 Landlock ABI；不支持返回 -1。"""
    if platform.system() != "Linux":
        return -1
    try:
        libc = _libc()
        libc.syscall.restype = ctypes.c_long
        abi = libc.syscall(
            _SYS_CREATE_RULESET, ctypes.c_void_p(0), ctypes.c_size_t(0),
            ctypes.c_uint32(_CREATE_RULESET_VERSION),
        )
        return int(abi) if abi >= 0 else -1
    except Exception:
        return -1


def available() -> bool:
    """ABI >= 4 才具备网络管控能力，才满足本模块的沙箱策略。"""
    return abi_version() >= 4


def prepare_ruleset(writable_dir, *, allow_net: bool = False) -> int:
    """在父进程创建并配置 Landlock ruleset，返回 ruleset fd。

    调用方负责在子进程 exec 后关闭该 fd（子进程用 apply_ruleset 施加限制）。
    fd 由 fork 自动继承；本函数不使用 CLOEXEC 创建 ruleset，确保子进程可见。
    """
    if not available():
        raise RuntimeError("Landlock ABI < 4，无法启用脚本沙箱")

    libc = _libc()
    libc.syscall.restype = ctypes.c_long

    handled_net = 0 if allow_net else _HANDLED_NET
    attr = _RulesetAttr(handled_access_fs=_HANDLED_FS, handled_access_net=handled_net)
    ruleset_fd = libc.syscall(
        _SYS_CREATE_RULESET, ctypes.byref(attr), ctypes.c_size_t(ctypes.sizeof(attr)),
        ctypes.c_uint32(0),
    )
    if ruleset_fd < 0:
        e = ctypes.get_errno()
        raise OSError(e, f"landlock_create_ruleset 失败: {os.strerror(e)}")

    dir_fd = -1
    try:
        raw = os.fsencode(str(writable_dir))
        dir_fd = libc.open(raw, _OPEN_FLAGS)
        if dir_fd < 0:
            e = ctypes.get_errno()
            raise OSError(e, f"打开沙箱可写目录失败 {writable_dir}: {os.strerror(e)}")
        rule = _PathBeneathAttr(allowed_access=_HANDLED_FS, parent_fd=dir_fd)
        rc = libc.syscall(
            _SYS_ADD_RULE, ctypes.c_int(ruleset_fd), ctypes.c_uint32(_RULE_PATH_BENEATH),
            ctypes.byref(rule), ctypes.c_uint32(0),
        )
        if rc < 0:
            e = ctypes.get_errno()
            raise OSError(e, f"landlock_add_rule 失败: {os.strerror(e)}")
    except Exception:
        libc.close(ruleset_fd)
        raise
    finally:
        if dir_fd >= 0:
            libc.close(dir_fd)
    return int(ruleset_fd)


def apply_ruleset(ruleset_fd: int) -> None:
    """在 fork 后的子进程中施加已配置好的 ruleset。

    先 prctl(PR_SET_NO_NEW_PRIVS, 1)——landlock_restrict_self 要求进程
    处于 no_new_privs 状态或具备 CAP_SYS_ADMIN，容器内 appuser 无该 capability，
    必须显式设置，否则 restrict_self 返回 EPERM（表现为 preexec_fn 抛异常）。
    随后只做 landlock_restrict_self 一次 syscall 并关闭 fd；不获取任何 Python
    锁，适合作为 Popen 的 preexec_fn 在多线程父进程场景使用。
    """
    libc = _libc()
    libc.syscall.restype = ctypes.c_long
    if not _set_no_new_privs(libc):
        e = ctypes.get_errno()
        raise OSError(e, f"prctl(PR_SET_NO_NEW_PRIVS) 失败: {os.strerror(e)}")
    rc = libc.syscall(_SYS_RESTRICT_SELF, ctypes.c_int(ruleset_fd), ctypes.c_uint32(0))
    if rc < 0:
        e = ctypes.get_errno()
        raise OSError(e, f"landlock_restrict_self 失败: {os.strerror(e)}")
    libc.close(ruleset_fd)


def restrict_self(writable_dir, *, allow_net: bool = False) -> None:
    """一步完成：准备 ruleset 并在当前进程施加限制（供测试/单进程场景使用）。"""
    fd = prepare_ruleset(writable_dir, allow_net=allow_net)
    apply_ruleset(fd)


# ---- 资源上限（§5.3 / §7.1 P2 ④）----
# 限制脚本子进程可消耗的内存/进程数/句柄/CPU，避免 fork 炸弹与 OOM 拖垮宿主机。
DEFAULT_AS_MB = 512
DEFAULT_NPROC = 64
DEFAULT_NOFILE = 256


def apply_rlimits(
    *, as_mb: int = DEFAULT_AS_MB, nproc: int = DEFAULT_NPROC,
    nofile: int = DEFAULT_NOFILE, cpu_s: int | None = None,
) -> None:
    """在 fork 后的子进程 preexec_fn 中施加资源上限；仅收紧不放大。"""
    limits: list[tuple[int, int, int]] = [
        (resource.RLIMIT_AS, int(as_mb) * 1024 * 1024, int(as_mb) * 1024 * 1024),
        (resource.RLIMIT_NPROC, int(nproc), int(nproc)),
        (resource.RLIMIT_NOFILE, int(nofile), int(nofile)),
    ]
    if cpu_s is not None:
        sec = max(1, int(cpu_s))
        limits.append((resource.RLIMIT_CPU, sec, sec + 5))
    for name, soft, hard in limits:
        cur_soft, cur_hard = resource.getrlimit(name)
        # 不放大父进程已设的更严格上限（cur_hard != RLIM_INFINITY 时取较小值）
        new_soft = min(soft, cur_soft) if cur_hard != resource.RLIM_INFINITY else soft
        new_hard = min(hard, cur_hard) if cur_hard != resource.RLIM_INFINITY else hard
        try:
            resource.setrlimit(name, (new_soft, new_hard))
        except (ValueError, OSError):
            # 某些平台不允许提高 hard limit 或不支持 NPROC，退而求其次按当前值收紧软限
            try:
                resource.setrlimit(name, (min(new_soft, cur_hard), cur_hard))
            except (ValueError, OSError):
                pass
