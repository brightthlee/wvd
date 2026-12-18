import tkinter as tk  # script.py 通过 from utils import * 使用 tk.*
import json
import os
import copy
import sys
import subprocess
import cv2
import time
import numpy as np
import glob
import gettext
import threading
from loguru import logger
from datetime import datetime

# 基础模块包括:
# LOGGER. 将输入写入到logger.txt文件中.
# CONFIG. 保存和写入设置.
# CHANGES LOG. 弹窗展示更新文档.
# TOOLTIP. 鼠标悬停时的提示.

############################################
# Windows 下隐藏子进程的控制台窗口, 避免打包为 --noconsole 后闪现 cmd 黑框.
CREATE_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

############################################
def HardExit(code=0):
    """立即结束进程.

    os._exit() 在加载了 .NET / WebView2 之后会等待 DLL 卸载, 产生约两秒的卡顿;
    Windows 下直接结束自身进程, 跳过这段等待.
    """
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        kernel32.TerminateProcess(kernel32.GetCurrentProcess(), code)
    os._exit(code)

############################################
def ClearMotw(paths):
    """清除 Windows 文件的 MOTW (Zone.Identifier 数据流), 返回清除数量.

    手动下载/解压的安装包可能带有 MOTW, 会让 Windows 阻止 pythonnet 加载 DLL.
    """
    if os.name != "nt":
        return 0

    cleared = 0
    for path in dict.fromkeys(paths):
        try:
            os.remove(path + ":Zone.Identifier")
            cleared += 1
        except FileNotFoundError:
            pass
        except OSError as exc:
            # 卷不支持备用数据流时视为本来就没有 MOTW
            if getattr(exc, "winerror", None) in (1, 50):
                continue
            logger.warning(f"清除 MOTW 失败: {path}: {exc}")
    return cleared

############################################
# 全局停止开关与可中断等待.
GlobalStopEvent = threading.Event()
# 勾选"本次执行完毕后停止"时置位; 当前这一轮完成后由脚本置位 GlobalStopEvent.
StopAfterRunEvent = threading.Event()

class StopRequested(BaseException):
    """用户要求停止任务时抛出.

    继承 BaseException, 避免被各处的 except Exception 当成普通错误吞掉.
    由 Farm() 最外层统一捕获并执行收尾.
    """

class TaskAborted(BaseException):
    """可预期的任务错误(例如画质设置导致选项无法识别).

    抛出位置已用 logger.error 向用户说明了原因, 这里只需要中止任务,
    不需要输出调用堆栈. 继承 BaseException, 避免被各处的 except Exception
    当成普通错误吞掉. 由 Farm() 最外层统一捕获并执行收尾.
    """

def Sleep(t=1):
    # 原实现: time.sleep(t)
    # 等价性: 停止信号未设置时, Event.wait(timeout=t) 会一直阻塞到超时并返回 False,
    #         与 time.sleep(t) 的等待效果相同.
    # 停止信号已设置(或等待期间被设置)时立即返回 True, 抛出 StopRequested.
    if GlobalStopEvent.wait(timeout=t):
        raise StopRequested()

############################################

LOGS_FOLDER_NAME = "logs"
os.makedirs(LOGS_FOLDER_NAME, exist_ok=True)

# 移除 loguru 默认 handler，配置自定义 sinks
logger.remove()

# 文件日志：自动轮转（每天），保留 3 天，多进程安全（enqueue=True）
logger.add(
    os.path.join(LOGS_FOLDER_NAME, "log_{time:YYMMDD-HHMMSS}.txt"),
    rotation="1 day",
    retention="3 days",
    enqueue=True,
    level="DEBUG",
    format="{time:YYYY-MM-DD HH:mm:ss} - {level} - [{module}:{function}:{line}] - {message}",
    encoding="utf-8",
)

# 控制台输出（INFO 级别），可通过函数动态添加/移除
_console_handler_id = None

def RegisterConsoleHandler():
    """添加控制台日志输出（避免重复添加）"""
    global _console_handler_id
    if _console_handler_id is not None:
        return
    _console_handler_id = logger.add(
        sys.stdout,
        level="INFO",
        format="{time:YYYY-MM-DD HH:mm:ss} - {level} - {message}",
        enqueue=True,
    )

# 重定向标准输出/错误到 loguru
class LoggerStream:
    """自定义流，将输出重定向到 loguru.

    同时把内容转发回原始 stdout/stderr: 一些 GUI 后端 (如 Linux 下的
    pywebview/GTK) 会在内部检查/使用 sys.stdout、sys.stderr 的真实文件
    描述符, 完全替换成不转发的对象会导致窗口加载回调卡死不触发.
    """
    def __init__(self, level, real_stream):
        self.level = level
        self.buffer = ''
        self._real = real_stream

    def write(self, message):
        self._real.write(message)
        self.buffer += message
        while '\n' in self.buffer:
            line, self.buffer = self.buffer.split('\n', 1)
            if line:
                logger.log(self.level, line)

    def flush(self):
        self._real.flush()
        if self.buffer:
            logger.log(self.level, self.buffer)
            self.buffer = ''

    def fileno(self):
        return self._real.fileno()

    def isatty(self):
        return self._real.isatty()

# 默认将 stdout/stderr 重定向到 loguru（可根据需要调用）
sys.stdout = LoggerStream("DEBUG", sys.stdout)
sys.stderr = LoggerStream("ERROR", sys.stderr)

# 自定义过滤器示例：只显示 summary 为 True 的记录
def summary_filter(record):
    return record["extra"].get("summary", False)

############################################
def ResourcePath(relative_path):
    """ 获取资源的绝对路径，适用于开发环境和 PyInstaller 打包环境 """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    return os.path.join(base_path, relative_path)

def LoadJson(path):
    try:
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                loaded_config = json.load(f)
                return loaded_config
        else:
            return {}   
    except json.JSONDecodeError:
        logger.error(f"错误: 无法解析 {path}。将使用默认配置。")
        return {}
    except Exception as e:
        logger.error(f"错误: 加载配置时发生错误: {e}。将使用默认配置。")
        return {}

def LoadImage(path):
    try:
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"[OpenCV 错误] 图片加载失败，路径可能不存在或图片损坏: {path}")
    except Exception as e:
        logger.error(f"加载图片失败: {str(e)}")
        return None
    return img

def SaveImage(scn, name=None, prefix = None):
    if not name:
        name = datetime.now().strftime('%y%m%d-%H%M%S.%f')[:-7]
    if not name.endswith(".png"):
        name = f"{name}.png"
    if prefix:
        name = f"{prefix}_{name}"
    file_path = os.path.join(LOGS_FOLDER_NAME, name)
    logger.info(f"截图已保存在{file_path}中.")
    cv2.imwrite(file_path, scn)

def CleanupOldLogFiles(days=3):
    """删除 logs 文件夹中超过指定天数的日志文件（.txt 和 .png）"""
    import time
    import glob

    now = time.time()
    cutoff = now - days * 86400  # 3 天前的秒数

    # 需要清理的文件模式
    patterns = [
        os.path.join(LOGS_FOLDER_NAME, "*.png"),        # 截图
        os.path.join(LOGS_FOLDER_NAME, "log_*.txt")     # 日志文件
    ]

    for pattern in patterns:
        for filepath in glob.glob(pattern):
            try:
                mtime = os.path.getmtime(filepath)
                if mtime < cutoff:
                    os.remove(filepath)
                    logger.debug(f"已删除过期文件: {filepath}")
            except Exception as e:
                logger.error(f"删除过期文件失败 {filepath}: {e}")
def CleanupUpdateTempFiles():
    """删除程序目录的 _update_restart.bat 和 __update_temp__ 文件夹"""
    import sys
    import shutil

    # 获取程序所在目录（兼容 PyInstaller 打包后的 exe 和普通脚本运行）
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)     # 打包成 exe 时
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))  # 源码运行时

    # 需要清理的目标
    bat_path  = os.path.join(base_dir, "_update_restart.bat")
    temp_dir  = os.path.join(base_dir, "__update_temp__")

    # 1. 删除 _update_restart.bat
    if os.path.isfile(bat_path):
        try:
            os.remove(bat_path)
            logger.debug(f"已删除更新脚本: {bat_path}")
        except Exception as e:
            logger.error(f"删除更新脚本失败 {bat_path}: {e}")

    # 2. 删除 __update_temp__ 文件夹（含其内容）
    if os.path.isdir(temp_dir):
        try:
            shutil.rmtree(temp_dir, ignore_errors=False)
            logger.debug(f"已删除更新临时目录: {temp_dir}")
        except Exception as e:
            logger.error(f"删除更新临时目录失败 {temp_dir}: {e}")

CleanupUpdateTempFiles()
CleanupOldLogFiles()
############################################
CONFIG_FILE = 'config.json'
def SaveConfigToFile(config_data):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, ensure_ascii=False, indent=4)
        logger.info(_("配置已保存。"))
        return True
    except Exception as e:
        logger.error(f"保存配置时发生错误: {e}")
        return False

def LoadRawConfigFromFile(config_file_path = CONFIG_FILE):
    if config_file_path == None:
        config_file_path = CONFIG_FILE
    return LoadJson((config_file_path))

def SetVarsInGeneralConfig(values):
    data = LoadRawConfigFromFile()
    general = data.get('GENERAL')
    if not isinstance(general, dict):
        general = {}
        data['GENERAL'] = general
    general.update(values)
    SaveConfigToFile(data)

def GetOneVarInGeneralConfig(var, default_value):
    data = LoadRawConfigFromFile()
    if 'GENERAL' in data:
        if var in data['GENERAL']:
            return data['GENERAL'][var]
    return default_value

############################################
LANGUAGE_SCRIPT = GetOneVarInGeneralConfig('LANGUAGE_SCRIPT', 'zh_CN')
LANGUAGE_GAME = GetOneVarInGeneralConfig('LANGUAGE_GAME', 'en_US')

localedir = ResourcePath("locale")
trans = gettext.translation('messages', localedir, languages=[LANGUAGE_SCRIPT], fallback=True)
trans.install()
_ = trans.gettext

###########################################
QUEST_FILE_BASE = 'resources/quest/quest.json'
DATABASE_FILE = 'resources/database.json' # Fixed game data (world map sweep, locations).
QUEST_FILE_MOD = 'mod/quest.json'
def _build_quest_data():
    try:
        base_data = LoadJson(ResourcePath(QUEST_FILE_BASE))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        logger.error(f"无法读取通用任务列表: {e}")
        raise

    merged = copy.deepcopy(base_data)

    if os.path.exists(QUEST_FILE_MOD):
        try:
            mod_data = LoadJson(QUEST_FILE_MOD)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            logger.warning(f"无法读取自定义任务列表: {e}, 跳过合并.")
            mod_data = {}

        for mod_key, mod_info in mod_data.items():
            if "_TYPE" not in mod_info or mod_info["_TYPE"] not in ("dungeon", "quest"):
                logger.error(f"自定义任务 '{mod_key}' 具有不合法的_TYPE值, 跳过.")
                continue

            has_local_name = "questName" in mod_info
            has_en_name = "questName_en_US" in mod_info
            if not has_local_name and not has_en_name:
                logger.error(f"自定义任务 '{mod_key}' 缺少任务名或者英文任务名, 跳过.")
                continue

            if has_local_name and not has_en_name:
                mod_info["questName_en_US"] = mod_info["questName"]
            elif has_en_name and not has_local_name:
                mod_info["questName"] = mod_info["questName_en_US"]

            mod_info["questCategory"] = "自定义"
            mod_info["questCategory_en_US"] = "Custom Requests"

            final_key = mod_key
            while final_key in merged:
                final_key += "_mod"
                mod_info["questName"] += "_自定义"
                mod_info["questName_en_US"] += "_mod"
            merged[final_key] = mod_info
            if final_key != mod_key:
                logger.info(f"自定义任务的内部代号 '{mod_key}' 和现有任务冲突, 修改为 '{final_key}'.")

    return merged

QUEST_DATA = _build_quest_data()
DATABASE = LoadJson(ResourcePath(DATABASE_FILE)) or {}

QUEST_CATEGORY_ORDER = {
    "最新任务": 0,
    "WHATS NEW": 0,
    "主线前三章" : 3,
    "Chapter 1,2 and 3":3,
    "主线第四章": 4,
    "Chapter 4": 4,
    "任务洞窟": 10,
    "Request Caves": 10,
    "FFXI联动": 11,
    "FFXI Cave": 11,
    "妖精" : 12,
    "Faerie" : 12,
    "矿石" : 20,
    "Ore": 20,
    "钓鱼": 21,
    "FISHING":21,
    "月常": 30,
    "Monthly Requests": 30,
    "其他": 999,
    "Other": 999
    }

def BuildQuestReflection():
    try:
        data = QUEST_DATA
        quest_reflect_map = {}
        seen_names = set()
        
        for quest_code, quest_info in data.items():
            quest_name = quest_info.get(f"questName_{LANGUAGE_SCRIPT}", quest_info["questName"])
            if quest_name in seen_names:
                raise ValueError(f"Duplicate questName found: '{quest_name}'")
            seen_names.add(quest_name)
            category = quest_info.get(f"questCategory_{LANGUAGE_SCRIPT}", quest_info["questCategory"])
            quest_reflect_map.setdefault(category, {})[quest_name] = quest_code

        sorted_categories = sorted(
            quest_reflect_map.keys(),
            key=lambda c: (QUEST_CATEGORY_ORDER.get(c, float('inf')), c)
        )
        quest_reflect_map = {cat: quest_reflect_map[cat] for cat in sorted_categories}
        
        return quest_reflect_map
    except KeyError as e:
        raise KeyError(f"不存在'questName'属性: {e}.")
    except json.JSONDecodeError as e:
        logger.info(f"Error at line {e.lineno}, column {e.colno}: {e.msg}")
        logger.info(f"Problematic text: {e.doc[e.pos-30:e.pos+30]}")
        exit()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"{e}")

###########################################
IMAGE_FOLDER = fr'resources/images'

def GetModPath(relative_path):
    """获取 mod 文件夹下的绝对路径。mod 位于程序根目录（exe 旁边或项目根目录）"""
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)          # 打包后 exe 所在目录
    else:
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))  # 源码运行时项目根目录
    return os.path.join(base_dir, "mod", relative_path)

def GetImageLanguageCandidates():
    candidates = []
    for lang in (LANGUAGE_GAME, 'common'): #, 'en_US'):
        if lang and lang not in candidates:
            candidates.append(lang)
    return candidates

def FindFileCaseInsensitive(dir_path, filename):
    """在 dir_path 下查找 filename, 大小写不一致也能找到.

    历史上代码里引用的模板名大小写和实际图片文件名并不总是一致(如 "returnText" vs
    "ReturnText.png"), 在不区分大小写的 Windows/Mac 文件系统上一直能跑, 到 Linux
    (大小写敏感)就会直接 FileNotFoundError.
    """
    target = os.path.join(dir_path, filename)
    if os.path.isfile(target):
        return target
    # A template name can carry sub folders ("LBC/Request"); every part of it is matched without case, not only the file name.
    current = dir_path
    parts = [p for p in filename.replace("\\", "/").split("/") if p]
    for index, part in enumerate(parts):
        if not os.path.isdir(current):
            return None
        wanted = part.lower()
        try:
            match = next((entry for entry in os.listdir(current) if entry.lower() == wanted), None)
        except OSError:
            return None
        if match is None:
            return None
        current = os.path.join(current, match)
    return current if os.path.isfile(current) else None
    filename_lower = filename.lower()
    try:
        for entry in os.listdir(dir_path):
            if entry.lower() == filename_lower:
                return os.path.join(dir_path, entry)
    except OSError:
        pass
    return None
# 模板图片内存缓存: {(LANGUAGE_GAME, shortPathOfTarget): ndarray}
# 首次加载后常驻内存, 后续直接取用, 避免重复读盘和解码.
TEMPLATE_IMAGE_CACHE = {}
# 已加载过的图片名集合, 用于记录哪些图片已经加载
LOADED_TEMPLATE_IMAGES = set()

def IsTemplateImageLoaded(shortPathOfTarget):
    return (LANGUAGE_GAME, shortPathOfTarget) in TEMPLATE_IMAGE_CACHE

def ClearTemplateImageCache():
    TEMPLATE_IMAGE_CACHE.clear()
    LOADED_TEMPLATE_IMAGES.clear()

def _CacheTemplateImage(shortPathOfTarget, img):
    TEMPLATE_IMAGE_CACHE[(LANGUAGE_GAME, shortPathOfTarget)] = img
    LOADED_TEMPLATE_IMAGES.add(shortPathOfTarget)
    return img

def LoadTemplateImage(shortPathOfTarget):
    cache_key = (LANGUAGE_GAME, shortPathOfTarget)
    cached = TEMPLATE_IMAGE_CACHE.get(cache_key)
    if cached is not None:
        logger.debug(f"使用缓存图片: {shortPathOfTarget}")
        return cached

    logger.debug(f"加载图片: {shortPathOfTarget}")
    # 统一分隔符: 调用处可能写 "a\b" (Windows 习惯) 或 "a/b"; "/" 在 Windows 上同样合法,
    # 转成 "/" 后两边文件系统都能正确解析, 不用在每个调用点改写路径.
    shortPathOfTarget = shortPathOfTarget.replace("\\", "/")
    image_filename = f"{shortPathOfTarget}.png"
    candidates = GetImageLanguageCandidates()

    for lang in candidates:
        resource_dir = ResourcePath(os.path.join(IMAGE_FOLDER, lang))
        resource_path = FindFileCaseInsensitive(resource_dir, image_filename)
        if resource_path:
            if (lang != LANGUAGE_GAME) and (lang != 'common'):
                logger.warning(f"图片 {shortPathOfTarget} 在语言 '{lang}' 下找到，但在当前语言 '{LANGUAGE_GAME}' 下未找到。")
            img = LoadImage(resource_path)
            if img is not None:
                return _CacheTemplateImage(shortPathOfTarget, img)

    mod_candidates = [
        os.path.join("images", image_filename),  # mod/images/...
        image_filename,                          # mod/...
    ]
    for rel in mod_candidates:
        rel_dir, rel_file = os.path.split(rel)
        mod_dir = GetModPath(rel_dir)
        mod_path = FindFileCaseInsensitive(mod_dir, rel_file)
        if mod_path:
            logger.debug(f"在 mod 中找到图片: {mod_path}")
            img = LoadImage(mod_path)
            if img is not None:
                return _CacheTemplateImage(shortPathOfTarget, img)

    raise FileNotFoundError(f"图片 {shortPathOfTarget} 不可用")

def reflectImage(folder, lang=LANGUAGE_GAME):
    pattern = os.path.join(IMAGE_FOLDER, lang, folder, '*.png')
    full_pattern = ResourcePath(pattern)
    png_files = glob.glob(full_pattern)
    img = sorted([os.path.splitext(os.path.basename(f))[0] for f in png_files])
    return img

# 只扫描当前语言目录: resources/images/{LANGUAGE}/dialogueChoices/*.png
DIALOG_OPTION_IMAGE_LIST = reflectImage('dialogueChoices')

# 只扫描 common 目录: resources/images/common/spellskill/char/*.png
CHAR_LIST = sorted(list({
    img.split('_')[0]
    for img in reflectImage(os.path.join('spellskill', 'char'), lang='common')
}))

CHAR_DISPLAY_TO_ID = {_(c): c for c in CHAR_LIST}
###########################################
SHAPE_TEMPLATE = {}
def registerTemplate(path, to_gray=True):
    img = LoadTemplateImage(path)

    if to_gray and img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    if img.dtype == np.uint8:
        gray = img
    else:
        img = img.astype(np.float32)
        if img.max() <= 1.0:
            img = img * 255.0
        gray = np.clip(img, 0, 255).astype(np.uint8)
    tmpl_f = gray.astype(np.float32) / 255.0

    gx_t = cv2.Sobel(tmpl_f, cv2.CV_32F, 1, 0, ksize=3)
    gy_t = cv2.Sobel(tmpl_f, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx_t ** 2 + gy_t ** 2) + 1e-6

    SHAPE_TEMPLATE[path] = {
        'gray':  gray,
        'gx_t':  gx_t / mag,
        'gy_t':  gy_t / mag,
        'side':  min(gray.shape[:2]),
        'shape': gray.shape[:2],
        'src':   img,
    }
    return SHAPE_TEMPLATE[path]
def loadShapeTemplate(name):
    if name in SHAPE_TEMPLATE:
        return SHAPE_TEMPLATE[name]
    else:
        return registerTemplate(name)
def checkShape(channel, tmpl_name,
               threshold=0.5, min_area=10.0, dedup_dist=None):
    t = loadShapeTemplate(tmpl_name)
    gx_t, gy_t = t['gx_t'], t['gy_t']

    if dedup_dist is None:
        dedup_dist = 0.5 * t['side']

    blurred = cv2.GaussianBlur(channel, (5, 5), 0)
    gx = cv2.Sobel(blurred, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(blurred, cv2.CV_32F, 0, 1, ksize=3)

    resp = (cv2.filter2D(gx, -1, gx_t, borderType=cv2.BORDER_CONSTANT) +
            cv2.filter2D(gy, -1, gy_t, borderType=cv2.BORDER_CONSTANT))

    max_val = resp.max()
    if max_val <= 0:
        return [], None

    norm_resp = resp / max_val
    binary = (norm_resp >= threshold).astype(np.uint8) * 255
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    detections = []
    for cnt in contours:
        if cv2.contourArea(cnt) < min_area:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        cx, cy = x + w // 2, y + h // 2
        score = float(norm_resp[y:y + h, x:x + w].max())
        detections.append({'center': (cx, cy), 'score': score, 'bbox': (x, y, w, h)})

    detections.sort(key=lambda d: d['score'], reverse=True)
    kept = []
    for det in detections:
        cx, cy = det['center']
        if not any((cx - k['center'][0]) ** 2 + (cy - k['center'][1]) ** 2 < dedup_dist ** 2
                   for k in kept):
            kept.append(det)

    return kept, norm_resp

def StateCombat_DetectArrow(screenshot):
    t = loadShapeTemplate("spellskill/arrow/mask3")
    dedup_dist = 0.5 * t['side']

    gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)
    r_channel = screenshot[:, :, 2]
    channel_data = [('Grey', gray), ('R', r_channel)]

    all_detections = []
    for label, ch in channel_data:
        dets, _ = checkShape(ch, "spellskill/arrow/mask3",
                             threshold=0.5, min_area=10,
                             dedup_dist=dedup_dist)
        for d in dets:
            d['label'] = label
            all_detections.append(d)

    all_detections.sort(key=lambda d: d['score'], reverse=True)
    kept = []
    for det in all_detections:
        cx, cy = det['center']
        if not any((cx - k['center'][0]) ** 2 + (cy - k['center'][1]) ** 2 < dedup_dist ** 2
                   for k in kept):
            kept.append(det)

    marked_img = screenshot.copy()
    for det in kept:
        x, y, w, h = det['bbox']
        cv2.rectangle(marked_img, (x, y), (x + w, y + h), (0, 255, 0), 2)
        cv2.putText(marked_img, f'{det["label"]}:{det["score"]:.2f}', (x, y - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

    results = [(d['center'][0], d['center'][1], d['score'], d['label']) for d in kept]
    return results, marked_img
def Fishing_IsReeling(screenshot, origin=(0, 0)):
    """True when the reeling control is on screen: a bright knob at (450,1245) inside a dark ring (900x1600 screen).
    origin: where the top left corner of `screenshot` is on the screen, when it is a cut-out around the control."""
    gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)
    yy, xx = np.ogrid[:gray.shape[0], :gray.shape[1]]
    dist = np.hypot(xx + origin[0] - 450, yy + origin[1] - 1245)
    return bool(gray[dist < 50].mean() > 90 and gray[(dist > 75) & (dist < 105)].mean() < 45)
# While reeling, a rod tip above this row means the rod is bent so far that the line is under too much tension. Measured on
# the reeling screen (900x1600): relaxed about 395, weak tension about 125, medium about 115, strong about 10 (the rod arches
# over the top). 60 is the point between medium and strong, leaning to strong, so the reel only stops when it really is strong.
ROD_TOO_BENT_TIP_Y = 60
ROD_MIN_CLIMB = 100 # A traced line shorter than this is not the rod.
ROD_STRAIGHT_ROW = 60 # The row where a rod that could not be traced is looked for to tell a straight rod from a bent one.
ROD_STRAIGHT_X = 810 # A rod that crosses ROD_STRAIGHT_ROW right of this runs straight up past the top (measured 840); a bent one has curled in by then (measured 752 to 778).
ROD_RELAXED_TIP_Y = 395 # Reading given to a straight rod whose tip is out of the screen: no bend, no tension.
def Fishing_RodTipY(screenshot):
    """Row of the fishing rod tip on the reeling screen (900x1600), or None when the rod cannot be followed.
    The rod is followed upward as a bright run, one row at a time and never more than 14 pixels away from the row below.
    The more the rod bends the higher its tip goes (about 300 when it is relaxed, near 0 when it arches over the top of the
    screen). The rod grip at the bottom is dark, and the reel and the hand are bright too, so the rod is looked for from row
    1076 upward: every bright run on the right of a row is tried as its start, from the right, and the first one that climbs
    at least ROD_MIN_CLIMB rows is the rod. When none does, the rod is hidden or outside the screen: either bent hard (it
    arches over the top, curled in at ROD_STRAIGHT_ROW) and the reading is None, or straight and relaxed with its tip above the
    screen (it crosses ROD_STRAIGHT_ROW at the right) and the reading is ROD_RELAXED_TIP_Y."""
    gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY).astype(np.int16)
    def Follow(x, start_y):
        tip_y, lost = start_y, 0
        for y in range(start_y - 4, 0, -4):
            lo, hi = int(max(x - 14, 0)), int(min(x + 14, 899))
            bright = np.where(gray[y-1:y+2, lo:hi+1].max(axis=0) > 85)[0]
            if len(bright) == 0:
                lost += 1
                if lost >= 4:
                    break
                continue
            lost = 0
            x = lo + float(np.mean(bright))
            tip_y = y
        return tip_y
    for start_y in range(1076, 880, -4):
        bright = gray[start_y-1:start_y+2, 700:900].max(axis=0) > 85
        edges = np.diff(np.concatenate(([0], bright.astype(np.int8), [0])))
        runs = list(zip(np.where(edges == 1)[0], np.where(edges == -1)[0] - 1)) # (first, last) of each bright run
        for first, last in reversed(runs):
            if last - first + 1 < 5:
                continue
            tip_y = Follow(700 + (first + last) / 2, start_y)
            if start_y - tip_y >= ROD_MIN_CLIMB:
                return tip_y
    top = gray[ROD_STRAIGHT_ROW-1:ROD_STRAIGHT_ROW+2, 560:900].max(axis=0) > 85
    runs = np.where(top)[0]
    if len(runs) >= 5 and 560 + float(np.mean(runs)) >= ROD_STRAIGHT_X:
        return ROD_RELAXED_TIP_Y
    return None
LINE_ROI = (0, 800, 300, 900) # Rows and columns where the fishing line runs from the rod tip down towards the water.
LINE_THIN = 28 # How much brighter than its surroundings (top-hat) a pixel must be to count as the thin fishing line.
LINE_MIN_LENGTH = 120 # Shortest run of line pixels taken as the fishing line.
LINE_ROD_BRIGHT = 85 # Brightness from which a pixel counts as part of the rod body.
LINE_ROD_BODY = 11 # Bright blobs thinner than this many pixels are not rod body (the line, the dotted outline of the rod).
LINE_ROD_REACH = 41 # A traced run this close to the rod body (pixels, over most of its length) is the rod outline, not the fishing line.
def Fishing_LineSlant(screenshot):
    """Lean of the fishing line on the reeling screen (900x1600): dx per dy going down, so 0 is a line hanging straight,
    negative is a line pulled to the left and positive one pulled to the right. None when no line can be found.
    The line is a thin bright dotted run: a top-hat keeps the thin things, and the longest steep run that does not lie on
    the rod (the rod body is thick, its dotted outline runs along it) is the line."""
    top, bottom, left, right = LINE_ROI
    gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)[top:bottom, left:right]
    thin = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    mask = cv2.dilate((thin > LINE_THIN).astype(np.uint8) * 255, np.ones((3, 3), np.uint8))
    body = cv2.morphologyEx((gray > LINE_ROD_BRIGHT).astype(np.uint8) * 255, cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (LINE_ROD_BODY, LINE_ROD_BODY)))
    near_rod = cv2.dilate(body, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * LINE_ROD_REACH + 1, 2 * LINE_ROD_REACH + 1))) > 0
    runs = cv2.HoughLinesP(mask, 1, np.pi / 180, threshold=60, minLineLength=LINE_MIN_LENGTH, maxLineGap=40)
    best = None
    for x1, y1, x2, y2 in ([] if runs is None else runs[:, 0]):
        if abs(y2 - y1) < 100:
            continue
        lean = (x2 - x1) / (y2 - y1)
        if abs(lean) > 0.8:
            continue
        along = np.linspace(0, 1, 20)
        xs = np.clip((x1 + (x2 - x1) * along).astype(int), 0, near_rod.shape[1] - 1)
        ys = np.clip((y1 + (y2 - y1) * along).astype(int), 0, near_rod.shape[0] - 1)
        if near_rod[ys, xs].mean() > 0.6:
            continue
        length = np.hypot(x2 - x1, y2 - y1)
        if best is None or length > best[0]:
            best = (length, lean)
    return None if best is None else float(best[1])
def Fishing_DetectBobber(screenshot):
    t = loadShapeTemplate("fishing/bobber")
    bobber = t['gray']
    side = t['side']

    r_channel = screenshot[:, :, 2].astype(np.float32)
    r_scaled = np.clip((r_channel - 14.0) * (255.0 / 86.0), 0, 255).astype(np.uint8)

    kept, _ = checkShape(r_scaled, "fishing/bobber",
                         threshold=0.5, min_area=10,
                         dedup_dist=0.5 * side)

    H, W = screenshot.shape[:2]
    final = []
    for det in kept:
        cx, cy = det['center']
        x1, y1 = max(cx - side // 2, 0), max(cy - side // 2, 0)
        x2 = min(cx + side // 2, W - 1)
        y2 = min(cy + side // 2, H - 1)
        roi = r_scaled[y1:y2, x1:x2]
        if roi.size == 0:
            continue
        tmpl = cv2.resize(bobber, (roi.shape[1], roi.shape[0]))
        match_score = float(
            (cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)[0][0] + 1.0) / 2.0
        )
        det['match_score'] = match_score
        if det['score'] >= 0.9 and match_score >= 0.8:
            final.append(det)

    marked = r_scaled.copy()
    for det in final:
        cx, cy = det['center']
        x1, y1 = max(cx - side // 2, 0), max(cy - side // 2, 0)
        x2 = min(cx + side // 2, marked.shape[1] - 1)
        y2 = min(cy + side // 2, marked.shape[0] - 1)
        cv2.rectangle(marked, (x1, y1), (x2, y2), 255, 2)
        cv2.putText(marked, f'DF:{det["score"]:.2f}', (x1, y1 - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, 255, 1)
        cv2.putText(marked, f'MA:{det["match_score"]:.2f}', (x1, y1 - 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, 255, 1)

    return [(d['center'][0], d['center'][1], d['score'], d['match_score'])
            for d in final], marked

BOBBER_MIN_COLOR_PIXELS = 5 # The bobber is red and green; this many such pixels in the bobber area mean something is still floating there.
BOBBER_MIN_SATURATION = 90 # The bobber's colours are saturated (measured 100 to 166); dull reflections are not.
BOBBER_MIN_VALUE = 55
BOBBER_GREEN_HUE = (60, 95) # OpenCV hue of the green stripe (measured about 77); the water is blue, about 103.
BOBBER_RED_HUE_FROM, BOBBER_RED_HUE_TO = 155, 8 # The red of the float (measured about 167), which wraps around hue 0.
def Fishing_BobberColorPixels(screenshot):
    # How much of the bobber shows: pixels in its own red and green. It falls while the bobber sinks and is about zero once it
    # is under. Not "anything that is not blue": reflections and lights on the water would be counted then.
    hsv = cv2.cvtColor(screenshot, cv2.COLOR_BGR2HSV)
    hue, saturation, value = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    colour = ((hue >= BOBBER_GREEN_HUE[0]) & (hue <= BOBBER_GREEN_HUE[1])) | (hue >= BOBBER_RED_HUE_FROM) | (hue <= BOBBER_RED_HUE_TO)
    return int((colour & (saturation > BOBBER_MIN_SATURATION) & (value > BOBBER_MIN_VALUE)).sum())

def Fishing_BobberVisible(screenshot):
    # The shape detector above misses a small or far bobber (its top is green there); a bite sinks it completely, so no colour is left.
    return Fishing_BobberColorPixels(screenshot) >= BOBBER_MIN_COLOR_PIXELS

# EOF