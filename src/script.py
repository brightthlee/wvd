
from ppadb.client import Client as AdbClient
from utils import *
from enum import Enum
import os
import shutil
import subprocess
import math
import threading
import random
from threading import Thread,Event
from pathlib import Path
import numpy as np
import copy
import struct

DUNGEON_TARGETS = BuildQuestReflection()

##################################################################
        
CONFIG_VAR_LIST = [
            #categor      var_name,                   type,          default_value
            ["GENERAL",   "EMU_PATH",                 tk.StringVar,  None],
            ["GENERAL",   "EMU_INDEX",                tk.IntVar,     0],
            ["GENERAL",   "ADB_ADRESS",               tk.StringVar,  "127.0.0.1:16384"],
            ["GENERAL",   "LAST_VERSION",             tk.StringVar,  None],
            ["GENERAL",   "LATEST_VERSION",           tk.StringVar,  None],
            ["GENERAL",   "DARK_THEME",               tk.BooleanVar, False],
            ["GENERAL",   "FARM_TARGET_TEXT",         tk.StringVar,  ""],
            ["GENERAL",   "FARM_TARGET",              tk.StringVar,  None],
            ["GENERAL",   "KARMA_ADJUST_REMAINING",   tk.StringVar,  "+0"],
            ["GENERAL",   "KARMA_MAINTAIN",            tk.BooleanVar, True],
            ["GENERAL",   "TASK_SPECIFIC_CONFIG",     tk.BooleanVar, False],
            ["GENERAL",   "STRATEGY",                 list         , [{
                                                                        "group_name": "柚子",
                                                                        "skill_settings": [
                                                                            {
                                                                                "role_var": "F 柚奈壬姬",
                                                                                "skill_var": "左上技能",
                                                                                "target_var": "不可用",
                                                                                "skill_lvl": 1
                                                                            }
                                                                        ]
                                                                    },
                                                                    {
                                                                        "group_name": "全自动战斗",
                                                                        "skill_settings": []
                                                                    },]],
            ["GENERAL",   "DEFAULT_OVERALL_STRATEGY",               tk.StringVar,  "全自动战斗"],
            ["GENERAL",   "LANGUAGE_SCRIPT",                        tk.StringVar,  "zh_CN"],
            ["GENERAL",   "LANGUAGE_GAME",                          tk.StringVar,  "en_US"],
            ["GENERAL",   "WEBSITE_ORG_TIME",                       tk.StringVar,  None],
            ["GENERAL",   "WEBSITE_ORG_TIME_OLD",                   tk.StringVar,  None],
            ["GENERAL",   "AM_REFRESH_TIME",                        tk.StringVar,  None],
            ["GENERAL",   "GET_DAILY_SUPPLY",                       tk.BooleanVar, False],
            ["GENERAL",   "ACTIVE_DAILY_MISSION",                   tk.BooleanVar, False],
            
            ["TEMPLATE",   "TASK_POINT_STRATEGY",                   dict,          {}],
            ["TEMPLATE",   "QUICK_DISARM_CHEST",                    tk.BooleanVar, False],
            ["TEMPLATE",   "WHO_WILL_OPEN_IT",                      tk.IntVar,     0],
            ["TEMPLATE",   "DO_COMBAT_RECOVER",                     tk.BooleanVar, True],
            ["TEMPLATE",   "DO_CHEST_RECOVER",                      tk.BooleanVar, True],
            ["TEMPLATE",   "RECOVER_WHEN_BEGINNING",                tk.BooleanVar, False],
            ["TEMPLATE",   "RECOVER_AFTER_REST",                    tk.BooleanVar, False],
            ["TEMPLATE",   "ACTIVE_REST",                           tk.BooleanVar, True],
            ["TEMPLATE",   "ACTIVE_ROYALSUITE_REST",                tk.BooleanVar, False],
            ["TEMPLATE",   "ACTIVE_TRIUMPH",                        tk.BooleanVar, False],
            ["TEMPLATE",   "ACTIVE_BEAUTIFUL_ORE",                  tk.BooleanVar, False],
            ["TEMPLATE",   "ACTIVE_FISHING",                        tk.BooleanVar, False],
            ["TEMPLATE",   "ACTIVE_DIGGING",                        tk.BooleanVar, False],
            ["TEMPLATE",   "ACTIVE_BEG_MONEY",                      tk.BooleanVar, False],
            ["TEMPLATE",   "MAX_TRY_LIMIT",                         tk.IntVar,     25],
            ["TEMPLATE",   "MAX_CRASH_LIMIT",                       tk.IntVar,     10],
            ["TEMPLATE",   "STARTUP_WAIT_TIME",                     tk.IntVar,     10],
            ["TEMPLATE",   "REST_INTERVEL",                         tk.IntVar,     1],
            ["TEMPLATE",   "ACTIVE_CSC",                            tk.BooleanVar, True],
            ["TEMPLATE",   "BYPASS_THE_WALL",                       tk.BooleanVar, False],
            ["TEMPLATE",   "RE_ASSEMBLE_PARTY",                     tk.BooleanVar, False],
            ["TEMPLATE",   "RE_ASSEMBLE_PARTY_INTERVAL",            tk.IntVar,     6],
            ["TEMPLATE",   "ACTIVE_PARTY_POSITION_RESTORE",         tk.BooleanVar, True],
            ["TEMPLATE",   "ACTIVE_RESTART_EMU",                    tk.BooleanVar, False],
            ["TEMPLATE",   "MAXIMUM_TIME_INTERVALS_BETWEEN_RESTARTING_EMU",     tk.IntVar, 6],
            ]
class FarmConfig:
    for attr_name, var_type, var_config_name, var_default_value in CONFIG_VAR_LIST:
        locals()[var_config_name] = var_default_value
    def __init__(self):
        #### 面板配置其他
        self._FINISHINGCALLBACK = None
        self._MSGQUEUE = None
        #### 底层接口
        self._ADBDEVICE = None
    def __getitem__(self, key):
        return getattr(self, key)
    def __getattr__(self, name):
        # 当访问不存在的属性时，抛出AttributeError
        raise AttributeError(_("FarmConfig对象没有属性'%s'") % name)
class RuntimeContext:
    #### 特殊事件
    _EVENT_COUNTERS = None

    #### 模拟器信息
    _RUNNING_EMU_PID = None # 全局变量
    #### 统计信息
    _LAPTIME = 0
    _TOTALTIME = 0
    _COUNTERDUNG = 0
    _COUNTERCOMBAT = 0
    _COUNTERCHEST = 0
    _TIME_COMBAT= 0
    _TIME_COMBAT_TOTAL = 0
    _TIME_CHEST = 0
    _TIME_CHEST_TOTAL = 0
    #### 其他临时参数
    _MEET_CHEST_OR_COMBAT = False
    _COMBATSPD = False
    _SUICIDE = False # 当有两个人死亡的时候(multipeopledead), 在战斗中尝试自杀.
    _MAXRETRYLIMIT = 20
    _ACTIVESPELLSEQUENCE = None
    _RECOVERAFTERREZ = False
    NEED_RECOVER_WHEN_REST = False
    _ZOOMWORLDMAP = False
    _CRASHCOUNTER = 0
    _IMPORTANTINFO = ""
    _RESUMEAVAILABLE = False
    _LANGUAGE_CHECKS_LEFT = 3 # The game language is checked at most this many times per run (see EnsureGameLanguage).
    _RESTARTS_WITHOUT_PROGRESS = 0 # Game restarts since the bot last got anywhere (see restartGame).
    _GO_CAPITAL_TRIED = False # The bot goes back to the capital at most once per run (see GoToCapitalSafely).
    _TITLE_TAP_TIME = 0 # When "Tap to Start" was last tapped, 0 while the title page is not showing.
    _TRAVEL = None # Screen position of the altar "Travel" button to press the next time the Harken menu shows up (see the "travel" target).
    _TRAVEL_DONE = False # Set by IdentifyState once the Travel button has been pressed, consumed by StateDungeon.
    _RESUMERE_TRY_COUNTER = 0 # 连续点击resume的次数, 多次点击会重启游戏.
    _BYPASSAFTERRESTART = True
    CURRENT_STRATEGY = {}
    NEED_RECOVER_WHEN_BEGINNING = True
    TASK_STEP_INDEX = 0
    REASSEMBLE_PARTY_PERIOD_INDEX = 0
    RESTART_EMU_TIMESTAMP = None # 上次启动/重启模拟器的时间戳.
    _SKIP_SCREENSHOT_WARNING = False # 截图返回是否包含错误代码.
    _PARTY_POSITION_BASELINE = None # 任务开始时记录的站位基准, 见RecordInitialPartyPositions().

    @staticmethod
    def record_special_event(name):
        # 只挂在本轮 RuntimeContext 上
        if RuntimeContext._EVENT_COUNTERS is None:
            RuntimeContext._EVENT_COUNTERS = {}
        RuntimeContext._EVENT_COUNTERS[name] = RuntimeContext._EVENT_COUNTERS.get(name, 0) + 1
class FarmQuest:
    _TARGETINFOLIST = None
    _EOT = None
    _FloorCheck = None
    _SPECIALDIALOGOPTION = None
    _SPECIALDIALOGOPTION_CALLBACK = None
    _SPECIALFORCESTOPINGSYMBOL = None
    _SPECIALJUNK = None
    _SPECIALJUNK_CALLBACK = None
    _TYPE = None
    _RTT = None # Return To Town, 回程时执行的流程
    _START = None # The city the quest starts from (a City_* world-map template); every quest sets it.
    _TIPS = None
    _KEEP_PROGRESS = False # Keep the remaining targets when the game is restarted inside the dungeon, instead of starting the target list over (for long multi-floor quests).
    _NOROUTE_DONE = False # When a position target is clicked and the game reports "route cannot be found", treat that target as done (for cells that cannot be stood on, such as teleporters).
    _RTT_ALWAYS = False # Return to town whenever the world map shows up after leaving the dungeon, ignoring the rest interval (for quests whose every lap starts in town).

    def __getattr__(self, name):
        # 当访问不存在的属性时，抛出AttributeError
        raise AttributeError(_("FarmQuest对象没有属性'%s'") % name)
class TargetInfo:
    def __init__(self, target: str, swipeDir: list = None, roi=None):
        self.target = target
        self.swipeDir = swipeDir
        self.roi = roi
    @property
    def swipeDir(self):
        return self._swipeDir

    @swipeDir.setter
    def swipeDir(self, inputValue):
        value = None
        match inputValue:
            case None:
                value = [None,
                        [100,100,700,1200],
                        [400,1200,400,100],
                        [700,800,100,800],
                        [400,100,400,1200],
                        [100,800,700,800],
                        ]
            case "左上":
                value = [[100,250,700,1200]]
            case "右上":
                value = [[700,250,100,1200]]
            case "右下":
                value = [[700,1200,100,250]]
            case "左下":
                value = [[100,1200,700,250]]
            case _:
                value = inputValue
        
        self._swipeDir = value

    @property
    def roi(self):
        return self._roi

    @roi.setter
    def roi(self, value):
        if value == "default":
            value = [[0,0,900,1600],[0,0,900,208],[0,1265,900,335],[0,636,137,222],[763,636,137,222], [336,208,228,77],[336,1168,228,97]]
        if self.target == "chest":
            if value == None:
                value = [[0,0,900,1600]]
            value += [[0,0,900,208],[0,1265,900,335],[0,636,137,222],[763,636,137,222], [336,208,228,77],[336,1168,228,97]]

        self._roi = value
##################################################################
def LoadQuest(farmtarget):
    logger.debug(f"读取任务{farmtarget}")
    if farmtarget in QUEST_DATA:
        data = QUEST_DATA[farmtarget]
    else:
        logger.error(_("任务列表已更新.请重新手动选择地下城任务."))
        return None
    
    # 创建 Quest 实例并填充属性
    quest = FarmQuest()
    for key, value in data.items():
        if key == "_TARGETINFOLIST":
            setattr(quest, key, [TargetInfo(*args) for args in value])
        elif hasattr(FarmQuest, key):
            setattr(quest, key, value)
        elif key in ["type","questName","questId","questCategory","questName_en_US","questCategory_en_US"]:
            pass
        else:
            logger.info(_("'%s'并不存在于FarmQuest中.") % key)
    
    return quest
##################################################################
def CMDLine(cmd):
    logger.debug(_("执行cmd命令: %s") % cmd)
    result = subprocess.run(cmd,shell=True, capture_output=True, text=True, timeout=10,encoding="utf-8", creationflags=CREATE_NO_WINDOW)
    
    stdout = (result.stdout or '').strip()
    stderr = (result.stderr or '').strip()

    if stdout or stderr:
        parts = ["***********"]
        if stdout:
            parts.append(_("cmd命令返回:{}").format(stdout))
            parts.append("***********")
        if stderr:
            parts.append(_("cmd命令错误:{}").format(stderr))
            parts.append("***********")
        parts.append(" ")
        logger.info("\n".join(parts))
    return result
def GetADBPathFromEmuPath(emu_path):
        adb_path = emu_path
        adb_path = adb_path.replace("HD-Player.exe", "HD-Adb.exe") # 蓝叠
        adb_path = adb_path.replace("MuMuPlayer.exe", "adb.exe") # mumu
        adb_path = adb_path.replace("MuMuNxDevice.exe", "adb.exe") # mumu
        if not os.path.exists(adb_path):
            logger.error(_("adb程序序不存在: {a}").format(a=adb_path))
            return None

        return adb_path
def IsMuMuAvailable(setting):
    """系统上是否配置了可用的 MuMu(或蓝叠)模拟器路径. 没有的话就只走纯 adb 流程."""
    emu_path = getattr(setting, "EMU_PATH", None)
    return bool(emu_path) and os.path.exists(emu_path)
def GetADBPath(setting):
    if IsMuMuAvailable(setting):
        adb_path = GetADBPathFromEmuPath(setting.EMU_PATH)
        if adb_path:
            return adb_path
    return shutil.which("adb") or "adb"
def IsTcpAddress(address):
    """ADB_ADRESS是否是 ip:port 这种网络地址. 本机USB连接时填的是设备序列号, 没有冒号+端口, 返回False."""
    if not address:
        return False
    parts = address.rsplit(":", 1)
    if len(parts) != 2:
        return False
    return parts[1].isdigit()
def CheckAndRecoverDevice(setting : FarmConfig, runtimeContext: RuntimeContext, FORCE_RESTART_EMU = False, FORCE_RESTART_ADB = False):
    if not setting.ADB_ADRESS:
        logger.error(_("ADB_ADRESS为空, 请先在设置里填写设备地址/序列号."))
        return None
    mumu_available = IsMuMuAvailable(setting)
    is_tcp_address = IsTcpAddress(setting.ADB_ADRESS)
    if not mumu_available:
        logger.info(_("未检测到MuMu模拟器路径, 将跳过模拟器管理, 只用adb连接设备."))
    if not is_tcp_address:
        logger.info(_("ADB_ADRESS不是ip:port格式, 视为本机(USB)连接, 将跳过adb connect."))
    def CheckEmulator():
        result = subprocess.run(
            "tasklist /FO CSV /NH | findstr \"MuMuNxDevice.exe MuMuPlayer.exe\"",
            shell=True,
            capture_output=True,
            text=True,
            creationflags=CREATE_NO_WINDOW
        )
        result_str = result.stdout.strip()
        logger.debug(result_str)
        split_results_list = result_str.split("\n")
        check_results_list = []
        for task in split_results_list:
            if not task:
                continue
            parts = task.split("\",\"")
            if len(parts) >= 2:
                try:
                    pid = int(parts[1])
                    check_results_list.append(pid)
                except ValueError:
                    pass
        return check_results_list
    def KillAdb():
        adb_path = GetADBPath(setting)
        try:
            logger.info(_("正在检查并关闭adb..."))
            # Windows 系统使用 taskkill 命令
            if os.name == "nt":
                subprocess.run(
                    f"taskkill /f /im adb.exe",
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,  # 不检查命令是否成功（进程可能不存在）
                    creationflags=CREATE_NO_WINDOW
                )
                Sleep(1)
                subprocess.run(
                    f"taskkill /f /im HD-Adb.exe",
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,  # 不检查命令是否成功（进程可能不存在）
                    creationflags=CREATE_NO_WINDOW
                )
            else:
                subprocess.run(
                    f"pkill -f {adb_path}",
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    creationflags=CREATE_NO_WINDOW
                )
            logger.info(_("已尝试终止adb"))
        except Exception as e:
            logger.error(_("终止模拟器进程时出错: {a}").format(a=str(e)))
    def KillEmulator():
        emulator_name = os.path.basename(setting.EMU_PATH)
        emulator_SVC = "MuMuVMMSVC.exe"
        try:
            logger.info(_("正在检查并关闭已运行的模拟器实例{a}...").format(a=emulator_name))
            # Windows 系统使用 taskkill 命令
            if os.name == "nt":
                if runtimeContext._RUNNING_EMU_PID:
                    logger.info(_("使用已知进程号{a}关闭模拟器...").format(a=runtimeContext._RUNNING_EMU_PID))
                    subprocess.run(
                        f"taskkill /IM /pid {runtimeContext._RUNNING_EMU_PID}",
                        shell=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,  # 不检查命令是否成功（进程可能不存在）
                        creationflags=CREATE_NO_WINDOW
                    )
                    Sleep(1)
                    subprocess.run(
                        f"taskkill /F /IM MuMuVMMHeadless.exe",
                        shell=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,  # 不检查命令是否成功（进程可能不存在）
                        creationflags=CREATE_NO_WINDOW
                    )
                    Sleep(1)
                else:
                    logger.info(_("模拟器uid未知, 全杀了."))
                    subprocess.run(
                        f"taskkill /f /im {emulator_name}",
                        shell=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,  # 不检查命令是否成功（进程可能不存在）
                        creationflags=CREATE_NO_WINDOW
                    )
                    Sleep(1)
                    subprocess.run(
                        f"taskkill /f /im {emulator_SVC}",
                        shell=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,  # 不检查命令是否成功（进程可能不存在）
                        creationflags=CREATE_NO_WINDOW
                    )
                    Sleep(1)

            # Unix/Linux 系统使用 pkill 命令
            else:
                subprocess.run(
                    f"pkill -f {emulator_name}",
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    creationflags=CREATE_NO_WINDOW
                )
                subprocess.run(
                    f"pkill -f {emulator_headless}",
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    creationflags=CREATE_NO_WINDOW
                )
            logger.info(_("已尝试终止模拟器进程: {a}".format(a=emulator_name)))
        except Exception as e:
            logger.error(_("终止模拟器进程时出错: {a}".format(a=str(e))))
        finally:
            # 重置进程号
            runtimeContext._RUNNING_EMU_PID = None

    def StartEmulator():
        hd_player_path = setting.EMU_PATH
        if not os.path.exists(hd_player_path):
            logger.error(_("模拟器启动程序不存在: {a}".format(a=hd_player_path)))
            return False
        
        cmd = ("\"{hd}\" control -v {a}").format(hd=hd_player_path, a=setting.EMU_INDEX)
        try:
            logger.info(_("启动模拟器: {a}".format(a=cmd)))

            # 启动前检查进程
            pre_result_list = CheckEmulator()

            subprocess.Popen(
                cmd, 
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=os.path.dirname(hd_player_path),
                creationflags=CREATE_NO_WINDOW)

            # 延时
            Sleep(5)

            # 启动后检查进程
            aft_results_list = CheckEmulator()

            logger.info(aft_results_list)
            new_tasks = [task for task in aft_results_list if task not in pre_result_list]
            if new_tasks:
                # 模拟器启动成功，pid捕获成功
                runtimeContext._RUNNING_EMU_PID = int(new_tasks[0])
                logger.info(_("模拟器启动开始，进程号为{a}".format(a=runtimeContext._RUNNING_EMU_PID)))

        except Exception as e:
            logger.error(_("启动模拟器失败: {a}".format(a=str(e))))
            return False
        
        logger.info(_("等待模拟器启动..."))
        Sleep(15)

        # 记录本次模拟器启动时间, 供定时强制重启判断使用.
        runtimeContext.RESTART_EMU_TIMESTAMP = time.time()
    def SetDisplayMetrics(serial):
        try:
            logger.info(_("设置设备分辨率与DPI: 900x1600, 240dpi..."))
            CMDLine(f"\"{adb_path}\" -s {serial} shell wm size 900x1600")
            CMDLine(f"\"{adb_path}\" -s {serial} shell wm density 240")
        except Exception as e:
            logger.error(_("设置设备分辨率/DPI时出错: {a}").format(a=str(e)))

    # 以上是内部函数
    ####################################
    # 功能实现

    if FORCE_RESTART_EMU and mumu_available:
        KillEmulator()
        Sleep(1)
        # 强制重启也刷新时间戳, 保证 RestartSignal 重试时不会重复重启.
        runtimeContext.RESTART_EMU_TIMESTAMP = time.time()

    if FORCE_RESTART_ADB:
        KillAdb()
        Sleep(1)

    MAXRETRIES = 20

    adb_path = GetADBPath(setting)

    for attempt in range(MAXRETRIES):
        logger.info(_("-----------------------\n开始尝试连接adb. 次数:{a}/{b}...").format(a=attempt + 1, b=MAXRETRIES))

        if attempt == 3:
            logger.info(_("失败次数过多, 尝试关闭adb."))
            KillAdb()

            # 我们不起手就关, 但是如果2次链接还是尝试失败, 那就触发一次强制重启.
        
        try:
            logger.info(_("检查adb服务..."))
            result = CMDLine(f"\"{adb_path}\" devices")
            if ("daemon not running" in result.stderr) or ("offline" in result.stdout):
                Sleep(2)
                result = CMDLine(f"\"{adb_path}\" devices")
                if ("daemon not running" in result.stderr) or ("offline" in result.stdout):
                    logger.info("adb服务未启动!\n启动adb服务...")
                    CMDLine(f"\"{adb_path}\" kill-server")
                    CMDLine(f"\"{adb_path}\" start-server")
                    Sleep(2)

            if is_tcp_address:
                logger.debug(_("尝试连接到adb..."))
                result = CMDLine(f"\"{adb_path}\" connect {setting.ADB_ADRESS}")
            else:
                logger.debug(_("本机(USB)连接, 跳过adb connect, 直接检查adb devices..."))

            result = CMDLine(f"\"{adb_path}\" devices")
            if ("{a}").format(a=setting.ADB_ADRESS) in result.stdout:
                logger.info(_("成功连接到设备!"))
                if mumu_available:
                    results_list = CheckEmulator()
                    logger.debug("{a}".format(a=results_list))
                    if len(results_list)==1:
                        runtimeContext._RUNNING_EMU_PID = int(results_list[0])
                        logger.info(_("模拟器进程号为{a}.".format(a=runtimeContext._RUNNING_EMU_PID)))
                    else:
                        logger.info(_("\n\n***********\n有多个模拟器已经启动, 无法识别进程号. 当需要重启模拟器的时候, 会重启所有模拟器.\n为了避免此问题, 请关闭目标模拟器, 并使用本脚本自动启动模拟器.\n\n"))
                break

            if mumu_available and ((not runtimeContext._RUNNING_EMU_PID) or (runtimeContext._RUNNING_EMU_PID not in CheckEmulator())):
                logger.info(_("模拟器未运行，尝试启动..."))
                StartEmulator()
                logger.info(_("模拟器(应该)启动完毕.\n 尝试连接到模拟器..."))
                result = CMDLine(f"\"{adb_path}\" connect {setting.ADB_ADRESS}")
                if result.returncode == 0 and ("connected" in result.stdout or "already" in result.stdout):
                    logger.info(_("成功连接到模拟器"))
                    break
                logger.info(_("无法连接. 检查adb端口."))

            logger.info(_("连接失败: {a}".format(a=result.stderr.strip())))
            Sleep(2)
            if mumu_available:
                KillEmulator()
            KillAdb()
            Sleep(2)
        except Exception as e:
            logger.error(_("重启ADB服务时出错: {a}".format(a=e)))
            Sleep(2)
            if mumu_available:
                KillEmulator()
            KillAdb()
            Sleep(2)
            return None
    else:
        logger.info(_("达到最大重试次数，连接失败"))
        return None

    try:
        client = AdbClient(host="127.0.0.1", port=5037)
        devices = client.devices()
        
        # 查找匹配的设备
        target_device = "{a}".format(a=setting.ADB_ADRESS)
        for device in devices:
            if device.serial == target_device:
                logger.info(_("成功创建设备对象: {a}".format(a=device.serial)))
                SetDisplayMetrics(device.serial)
                return device
    except Exception as e:
        logger.error(_("创建ADB设备时出错: {a}".format(a=e)))
    
    return None
##################################################################
def CutRoI(screenshot, roi):
    """
    screenshot: 输入图像
    roi: 列表，第一个元素是 (x, y, w, h) 作为main_rect，后续元素是需要涂黑的矩形
    返回: 只包含 main_rect 区域的图像，其中与其他 RoI 重叠的部分已被涂黑
    """
    if roi is None or len(roi) == 0:
        return screenshot

    # 第一个是 main_rect，其余是需要涂黑的区域
    main_rect = roi[0]
    other_rects = roi[1:] if len(roi) > 1 else []

    img_h, img_w = screenshot.shape[:2]

    # 在原图上直接涂黑其他 RoI（注意边界裁剪）
    for rect in other_rects:
        x, y, w, h = rect
        x_start = max(0, x)
        y_start = max(0, y)
        x_end = min(img_w, x + w)
        y_end = min(img_h, y + h)

        if x_start < x_end and y_start < y_end:
            screenshot[y_start:y_end, x_start:x_end] = 0

    # 裁剪出 roi1 区域
    x1, y1, w1, h1 = main_rect
    x1_start = max(0, x1)
    y1_start = max(0, y1)
    x1_end = min(img_w, x1 + w1)
    y1_end = min(img_h, y1 + h1)

    if x1_start >= x1_end or y1_start >= y1_end:
        logger.error("错误:roi1范围无效.")
        return screenshot  # 无效 roi1，返回原图

    main_img = screenshot[y1_start:y1_end, x1_start:x1_end].copy()
    return main_img
##################################################################
def Factory():
    setting =  None
    quest = None
    runtimeContext = RuntimeContext()
    runtimeContext = None
    ##################################################################
    def ResetDevice(force_restart_emu=False, force_restart_adb = False):
        nonlocal setting # 修改device
        nonlocal runtimeContext
        if device := CheckAndRecoverDevice(setting, runtimeContext, force_restart_emu, force_restart_adb):
            setting._ADBDEVICE = device
            logger.info(_("ADB服务成功启动，设备已连接."))
    def DeviceShell(cmdStr):
        while True:
            if GlobalStopEvent.is_set():
                raise StopRequested()
            logger.debug(_("DeviceShell {a}".format(a=cmdStr)))

            conn = None
            exception = None
            result = None
            completed = Event()

            def adb_command_thread():
                nonlocal conn, exception, result
                try:
                    if setting._ADBDEVICE is None:
                        raise RuntimeError(_("ADB设备未连接"))
                    conn = setting._ADBDEVICE.create_connection(timeout=5)
                    conn.send("shell:" + cmdStr)
                    result = conn.read_all().decode("utf-8")
                except Exception as e:
                    exception = e
                finally:
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception:
                            pass
                    completed.set()

            thread = Thread(target=adb_command_thread, daemon=True)
            thread.start()

            try:
                if not completed.wait(timeout=7):
                    logger.warning(_("ADB命令执行超时: {a}".format(a=cmdStr)))
                    # 关掉 worker 正在读的 socket, 让阻塞的 recv 立刻返回并结束线程.
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception:
                            pass
                    thread.join(timeout=1)
                    if thread.is_alive():
                        logger.warning(_("ADB命令线程未能退出: {a}".format(a=cmdStr)))
                    raise TimeoutError(_("ADB命令在7秒内未完成"))

                if exception is not None:
                    raise exception

                return result
            except TimeoutError:
                logger.info(_("ADB超时, 尝试重启ADB或模拟器程序..."))
                ResetDevice(force_restart_adb=True)
                Sleep(1)
            except (RuntimeError, ConnectionError, cv2.error, OSError) as e:
                logger.warning(_("ADB操作失败 ({a}): {b}").format(a=type(e).__name__, b=e))
                logger.info(_("ADB操作失败, 尝试重启ADB或模拟器程序..."))
                ResetDevice()
                Sleep(1)
            except Exception as e:
                # 非预期异常直接抛出
                logger.error(_("非预期的ADB异常({a}): {b}").format(a=type(e).__name__, b=e))
                raise
    
    def ScreenShot():
        try:
            focus = DeviceShell("dumpsys window | grep mCurrentFocus")
            if "wizardry" not in focus:
                # 游戏不在前台, 先分清是设备息屏/锁屏(唤醒即可)还是游戏真的不在了(需要重启游戏),
                # 否则设备睡着时会一直误判成"游戏未启动"反复重启游戏, 而屏幕本身并没有亮.
                wakefulness = DeviceShell("dumpsys power | grep mWakefulness=")
                if ("Asleep" in wakefulness) or ("Dozing" in wakefulness):
                    logger.error(_("检测到设备处于息屏/锁屏状态, 尝试唤醒."))
                    DeviceShell("input keyevent KEYCODE_WAKEUP")
                    Sleep(1)
                else:
                    logger.error("游戏未启动!")
                    restartGame(skip_screenshot=True)
        except Exception as e:
            if isinstance(e,RestartSignal):
                logger.error("截个图也能遇见崩溃吗...")
                pass

        nonlocal runtimeContext

        t = time.time()
        class AppKeepAliveError(Exception):
            pass

        while True:
            if GlobalStopEvent.is_set():
                raise StopRequested()
            try:
                serial = setting._ADBDEVICE.serial

                # 1. 根据运行情况选择指令
                if not runtimeContext._SKIP_SCREENSHOT_WARNING:
                    cmd = "screencap"
                else:
                    cmd = "screencap 2>/dev/null"
                process_result = subprocess.run(
                    [GetADBPath(setting), "-s", serial, "exec-out",
                    cmd],
                    capture_output=True,
                    timeout=15,
                    creationflags=CREATE_NO_WINDOW
                )

                if process_result.stderr:
                    logger.error(_("截图命令报错: {a}".format(
                        a=process_result.stderr.decode('utf-8', errors='ignore'))))
                    raise RuntimeError(_("截图命令报错"))

                raw_data = process_result.stdout

                
                if len(raw_data) < 12:
                    logger.error(_("截图数据不足12字节(无头信息)"))
                    raise RuntimeError(_("截图数据异常"))

                    # 尝试解析宽高
                w, h, fmt = struct.unpack("<III", raw_data[:12])

                # 2. 合理性校验（若合法则跳出循环）
                if not (0 < w <= 16384 and 0 < h <= 16384):
                    # 特殊警告：开启应用保活导致的多显示器提示
                    if raw_data.startswith(
                        b'[Warning] Multiple displays were found, but no display id was specified! '
                        b'Defaulting to the first display found, however this default is not guaranteed '
                        b'to be consistent across captures. A display id should be specified.\n'
                    ):
                        raise AppKeepAliveError("你开启了应用保活, 请关闭.")

                    if not runtimeContext._SKIP_SCREENSHOT_WARNING:
                        logger.error(f"无法识别的截屏数据，头部内容: {raw_data[:400]}")
                        logger.error(f"将在之后截图时跳过所有警告信息.")
                        runtimeContext._SKIP_SCREENSHOT_WARNING = True
                        return ScreenShot()
                    else:
                        logger.error(f"再次收到非法数据，头部内容: {raw_data[:400]}")
                        raise RuntimeError("截图数据异常，无法修复")

                # 3. 后续原始处理
                expected_pixels = w * h * 4
                pixels_data = raw_data[12:]

                if len(pixels_data) == expected_pixels:
                    pass
                elif len(pixels_data) > expected_pixels:
                    pixels_data = pixels_data[:expected_pixels]
                else:
                    logger.error(_("数据长度校验失败: 头部声明 {a}x{b}x4={d}, 实际收到 {c}.").format(
                        a=w, b=h, c=len(pixels_data), d=expected_pixels))
                    raise RuntimeError(_("截图数据不完整"))

                image = np.frombuffer(pixels_data, dtype=np.uint8)
                image = image.reshape((h, w, 4))
                image = cv2.cvtColor(image, cv2.COLOR_RGBA2BGR)

                current_h, current_w = image.shape[:2]
                if (current_h, current_w) != (1600, 900):
                    if (current_h, current_w) == (900, 1600):
                        logger.debug(_("截图尺寸错误: 当前{a}, 检测为横屏.".format(a=image.shape)))
                        image = image.transpose(1, 0, 2)

                    else:
                        logger.error(_("截图尺寸错误: 期望(1600,900), 实际({a},{b}).".format(
                            a=current_h, b=current_w)))
                        raise RuntimeError(_("分辨率异常: {a}x{b}".format(a=current_w, b=current_h)))

                return image

            except subprocess.TimeoutExpired:
                logger.warning(_("截图超时 (Subprocess)"))
                logger.info(_("ADB操作失败, 尝试重启ADB或模拟器程序..."))
                ResetDevice(force_restart_adb=True)

            except Exception as e:
                logger.debug(_("截图发生异常: {a}".format(a=e)))
                if isinstance(e, (AttributeError, RuntimeError, ConnectionResetError, cv2.error)):
                    logger.info(_("ADB操作失败/数据错误, 尝试重启ADB或模拟器程序..."))
                    ResetDevice()
                if isinstance(e, (AppKeepAliveError)):
                    logger.info(_("你开启了应用保活, 请关闭.\n请在\"设备设置-其他-应用运行\"中关闭."))
                    GlobalStopEvent.set()
                    return

                Sleep(1)

    # Templates that look the same on several screens, searched in the one place where the screen we want has them. Used
    # when a call gives no region of its own. worldmapflag is the X of the world map (bottom right); the party window has
    # the same X at the bottom left and used to be taken for the world map.
    TEMPLATE_DEFAULT_ROI = {"worldmapflag": [[700, 1400, 200, 200]]}
    def _check(screenImage, template, roi = None, outputMatchResult = False, shortPathOfTarget = None):
        screenshot = screenImage.copy()
        if (screenshot is None) or (screenshot.size == 0) or (bool(np.all(screenshot == screenshot[0, 0]))):
            logger.debug(_("截图数据无效"))
            return None, 0
        pos = None
        if not roi and shortPathOfTarget in TEMPLATE_DEFAULT_ROI:
            roi = TEMPLATE_DEFAULT_ROI[shortPathOfTarget]
        search_area = CutRoI(screenshot, roi)
        try:
            result = cv2.matchTemplate(search_area, template, cv2.TM_CCOEFF_NORMED)
        except Exception as e:
                logger.error("{a}".format(a=e))
                logger.info("{a}".format(a=e))
                if isinstance(e, (cv2.error)):
                    logger.info(_("cv2异常."))
                    # SaveImage(screenshot,"cv2异常")
                    return None, 0

        underscore, max_val, underscore, max_loc = cv2.minMaxLoc(result)

        if outputMatchResult:
            SaveImage(search_area,prefix = f"check_origin_{shortPathOfTarget}")
            cv2.rectangle(search_area, max_loc, (max_loc[0] + template.shape[1], max_loc[1] + template.shape[0]), (0, 255, 0), 1)
            SaveImage(search_area,prefix = f"check_matched_{shortPathOfTarget}")

        if roi is None or len(roi) == 0:
            pos=[max_loc[0] + template.shape[1]//2,
                 max_loc[1] + template.shape[0]//2]
        else:
            pos=[roi[0][0] + max_loc[0] + template.shape[1]//2,
                 roi[0][1] + max_loc[1] + template.shape[0]//2]
        return pos,max_val
    def CheckIf(screenImage, shortPathOfTarget, roi = None, outputMatchResult = False):
        pos, max_val = _check(screenImage, LoadTemplateImage(shortPathOfTarget), roi, outputMatchResult,shortPathOfTarget)

        if max_val < 0.8:
            logger.debug(_("匹配失败: {a}的匹配程度为{b:.2f}%, 不足阈值.".format(a=shortPathOfTarget, b=max_val*100)))
            return None
        else:
            logger.debug(_("匹配成功: {a}的匹配程度为{b:.2f}%, 位于{c}.".format(a=shortPathOfTarget, b=max_val*100,c=pos)))
            return pos
    def CheckHow(screenImage, shortPathOfTarget, roi = None, outputMatchResult = False):
        pos, max_val = _check(screenImage, LoadTemplateImage(shortPathOfTarget), roi, outputMatchResult,shortPathOfTarget)

        logger.debug(_("匹配检测: {a}的匹配程度为{b:.2f}%, 位于{c}.".format(a=shortPathOfTarget,b=max_val*100, c=pos)))
        return max_val
    def CheckIf_MultiRect(screenImage, shortPathOfTarget):
        template = LoadTemplateImage(shortPathOfTarget)
        screenshot = screenImage
        result = cv2.matchTemplate(screenshot, template, cv2.TM_CCOEFF_NORMED)

        threshold = 0.8
        ys, xs = np.where(result >= threshold)
        h, w = template.shape[:2]
        rectangles = list([])

        for (x, y) in zip(xs, ys):
            rectangles.append([x, y, w, h])
            rectangles.append([x, y, w, h]) # 复制两次, 这样groupRectangles可以保留那些单独的矩形.
        rectangles, underscore = cv2.groupRectangles(rectangles, groupThreshold=1, eps=0.5)
        pos_list = []
        for rect in rectangles:
            x, y, rw, rh = rect
            center_x = x + rw // 2
            center_y = y + rh // 2
            pos_list.append([center_x, center_y])
            # cv2.rectangle(screenshot, (x, y), (x + w, y + h), (0, 255, 0), 2)
        # cv2.imwrite("Matched_Result.png", screenshot)
        return pos_list
    def CheckIf_FocusCursor(screenImage, shortPathOfTarget):
        template = LoadTemplateImage(shortPathOfTarget)
        screenshot = screenImage
        result = cv2.matchTemplate(screenshot, template, cv2.TM_CCOEFF_NORMED)

        threshold = 0.80
        underscore, max_val, underscore, max_loc = cv2.minMaxLoc(result)
        logger.debug(_("搜索到疑似{a}, 匹配程度:{b:.2f}%".format(a=shortPathOfTarget, b=max_val*100)))
        if max_val >= threshold:
            if max_val<=0.9:
                logger.debug(_("警告: {a}的匹配程度超过了80%但不足90%".format(a=shortPathOfTarget)))

            cropped = screenshot[max_loc[1]:max_loc[1]+template.shape[0], max_loc[0]:max_loc[0]+template.shape[1]]
            SIZE = 15 # size of cursor 光标就是这么大
            left = (template.shape[1] - SIZE) // 2
            right =  left+ SIZE
            top = (template.shape[0] - SIZE) // 2
            bottom =  top + SIZE
            midimg_scn = cropped[top:bottom, left:right]
            miding_ptn = template[top:bottom, left:right]
            # SaveImage(midimg_scn,"miding_scn.png", )
            # SaveImage(miding_ptn,"miding_ptn.png")
            gray1 = cv2.cvtColor(midimg_scn, cv2.COLOR_BGR2GRAY)
            gray2 = cv2.cvtColor(miding_ptn, cv2.COLOR_BGR2GRAY)
            mean_diff = cv2.absdiff(gray1, gray2).mean()/255
            logger.debug(_("中心匹配检查:{a:.2f}".format(a=mean_diff)))

            if mean_diff<0.2:
                return True
        return False
    def CheckIf_ResumeEnabled(screenImage):
        """Return the position of the resume button, or None if it is dimmed (disabled).
        After a game restart the resume button is dimmed and pressing it does nothing, yet the
        template still matches at about 95%, so the brightness has to be checked as well.
        Measured mean gray level of the button area: about 63 when enabled, about 36 when dimmed."""
        pos = CheckIf(screenImage, "resume")
        if not pos:
            return None
        h, w = LoadTemplateImage("resume").shape[:2]
        x0, y0 = int(pos[0] - w // 2), int(pos[1] - h // 2)
        patch = screenImage[max(y0, 0):y0 + h, max(x0, 0):x0 + w]
        if patch.size == 0:
            return pos
        brightness = float(cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).mean())
        logger.debug(f"resume按钮亮度: {brightness:.1f}")
        if brightness < 50:
            logger.info(_("resume按钮是暗的(亮度{a:.1f}), 视为不可用.".format(a=brightness)))
            return None
        return pos
    def CheckIf_ReachPosition(screenImage,targetInfo : TargetInfo):
        screenshot = screenImage
        position = targetInfo.roi
        position = [max(33, min(position[0], 866)), max(33, min(position[1], 1566))]
        cropped = screenshot[position[1]-33:position[1]+33, position[0]-33:position[0]+33]

        for i in range(4):
            pos, max_val = _check(cropped, LoadTemplateImage(f"cursor_{i}"))

            logger.debug(_("目标格搜索{a}, 匹配程度:{b:.2f}%".format(a=position, b=max_val*100)))
            if max_val > 0.8:
                logger.debug(_("已达到检测阈值."))
                return None 
        return position
    def CheckIf_throughStair(screenImage,targetInfo : TargetInfo):
        stair_img = ["stair_up","stair_down","stair_teleport"]
        screenshot = screenImage
        position = targetInfo.roi
        cropped = screenshot[position[1]-33:position[1]+33, position[0]-33:position[0]+33]
        threshold = 0.8
        
        if (targetInfo.target not in stair_img):
            # 验证楼层
            pos, max_val = _check(screenshot, LoadTemplateImage(targetInfo.target))

            logger.debug(_("搜索楼层标识{a}, 匹配程度:{b:.2f}%".format(a=targetInfo.target,b=max_val*100)))
            if max_val > threshold:
                logger.info(_("楼层正确, 判定为已通过"))
                return None
            return position
            
        else: #equal: targetInfo.target IN stair_img
            pos, max_val = _check(cropped, LoadTemplateImage(targetInfo.target))

            logger.debug(_("搜索楼梯{a}, 匹配程度:{b:.2f}%".format(a=targetInfo.target, b=max_val*100)))
            if max_val > threshold:
                logger.info(_("判定为楼梯存在, 尚未通过."))
                return position
            return None
    def CheckIf_harkenStair(screenImage,targetInfo: TargetInfo):
        screenshot = screenImage
        target = targetInfo.target
        correctStair = targetInfo.roi
        threshold = 0.80

        isInCorrectStair = True

        if (correctStair != None) and isinstance(correctStair, str) and correctStair.startswith('stair_'):
            pos, max_val = _check(screenshot, LoadTemplateImage(correctStair))

            logger.debug(_("楼层验证中, 目标楼层标识{a}, 匹配程度:{b:.2f}%".format(a=correctStair,b=max_val*100)))
            if max_val > threshold:
                logger.info(_("楼层验证判定通过, 当前处于正确楼层."))
                isInCorrectStair = True
            else:
                isInCorrectStair = False
        
        if not isInCorrectStair:
            logger.info(_("目前处于错误的楼层中, 可能是由于错误点击导致的, 开始全地图搜索哈肯."))
            pos = StateMap_FindSwipeClick(TargetInfo('harken', None, None))
            if pos == None:
                pos = StateMap_FindSwipeClick(TargetInfo('Bharken', None, None))
            return pos
        if isInCorrectStair:
            pos, max_val = _check(screenshot, LoadTemplateImage(target))

            logger.debug(_("哈肯搜索, 目标{a}, 匹配程度:{b:.2f}%".format(a=target,b=max_val*100)))
            if max_val > threshold:
                logger.info(_("哈肯搜索, 已找到哈肯."))
                return pos
            return None

    def CheckFloorName(screenImage, template_name, errorThreshold=0.1):
        """
        检查 screen 固定区域(150, 65, 600, 50)的楼层名是否与 template 匹配。
        - template 尺寸必须与 RoI 一致(600x50), 否则直接跳过。
        - 对每个模板做两次比较(取误差率较小者):
            * 缩放前: 模板原图 -> 灰度 -> Otsu 二值化 -> 与 RoI 逐像素比较。
            * 缩放后: 模板宽度 600->613(高度不变) -> 左删6列、右删7列
                    -> 灰度 -> Otsu 二值化 -> 与 RoI 逐像素比较。
        - 误差率 <= errorThreshold(默认 7.5%) 判定通过。
        - template_name 可以是 str, 也可以是 [str]; 列表时匹配任一即通过。
        """
        screenshot = screenImage.copy()
        if (screenshot is None) or (screenshot.size == 0) or (bool(np.all(screenshot == screenshot[0, 0]))):
            logger.error(_("截图数据无效, 跳过楼层检测."))
            return True

        # 固定 RoI: x=150, y=65, w=600, h=50
        search_area = CutRoI(screenshot, [[150, 65, 600, 50]])

        # 统一成列表处理
        if isinstance(template_name, str):
            template_names = [template_name]
        else:
            template_names = list(template_name)

        if not template_names:
            logger.error(_("模板名列表为空, 跳过楼层检测."))
            return True

        # 灰度化 RoI(只需一次)
        screen_gray = cv2.cvtColor(search_area, cv2.COLOR_BGR2GRAY) if search_area.ndim == 3 else search_area

        # 二值化 RoI(Otsu 自动阈值, 只需一次)
        not_use, screen_bin = cv2.threshold(screen_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # ---- 缩放参数 ----
        NEW_WIDTH = 613             # 放大后的宽度
        CROP_LEFT = 6               # 左边删掉的列数
        CROP_RIGHT = 7              # 右边删掉的列数

        best_rate = 1.0
        best_name = None
        best_stage = None           # "缩放前" 或 "缩放后"

        for name in template_names:
            template = LoadTemplateImage(name)

            # template 尺寸必须与 RoI 一致
            if template is None or search_area.shape[:2] != template.shape[:2]:
                logger.error(_("模板[{n}]尺寸与RoI不一致: RoI={a}, template={b}, 跳过该模板".format(
                    n=name,
                    a=search_area.shape[:2],
                    b=(template.shape[:2] if template is not None else None))))
                continue

            # ---------- 第一次比较: 缩放前 ----------
            template_gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY) if template.ndim == 3 else template
            not_use, template_bin = cv2.threshold(template_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

            h = min(screen_bin.shape[0], template_bin.shape[0])
            w = min(screen_bin.shape[1], template_bin.shape[1])
            a = screen_bin[:h, :w]
            b = template_bin[:h, :w]
            rate_before = int(np.count_nonzero(a != b)) / a.size

            # ---------- 第二次比较: 缩放后 ----------
            th, tw = template.shape[:2]
            scaled = cv2.resize(template, (NEW_WIDTH, th), interpolation=cv2.INTER_LINEAR)
            scaled = scaled[:, CROP_LEFT:NEW_WIDTH - CROP_RIGHT]      # 左删6、右删7 -> 600 宽
            scaled_gray = cv2.cvtColor(scaled, cv2.COLOR_BGR2GRAY) if scaled.ndim == 3 else scaled
            not_use, scaled_bin = cv2.threshold(scaled_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

            h2 = min(screen_bin.shape[0], scaled_bin.shape[0])
            w2 = min(screen_bin.shape[1], scaled_bin.shape[1])
            a2 = screen_bin[:h2, :w2]
            b2 = scaled_bin[:h2, :w2]
            rate_after = int(np.count_nonzero(a2 != b2)) / a2.size

            # 取两次中误差更小的
            if rate_after < rate_before:
                name_best_rate = rate_after
                name_best_stage = "缩放后"
            else:
                name_best_rate = rate_before
                name_best_stage = "缩放前"

            # 记录全局最佳(便于失败时打日志)
            if name_best_rate < best_rate:
                best_rate = name_best_rate
                best_name = name
                best_stage = name_best_stage

            # 只要有一个模板通过即可
            if name_best_rate <= errorThreshold:
                logger.debug(_("楼层名匹配成功: 模板[{n}], 阶段[{s}], 错误率{r:.2f}%.".format(
                    n=name, s=name_best_stage, r=name_best_rate * 100)))
                return True

        # 全部未通过
        if best_name is None:
            logger.info(_("楼层名匹配失败: 所有模板均因尺寸不一致被跳过."))
        else:
            logger.info(_("楼层名匹配失败: 最佳模板[{n}], 阶段[{s}], 错误率{r:.2f}%, 超过阈值{c:.0f}%.".format(
                n=best_name,
                s=best_stage,
                r=best_rate * 100,
                c=errorThreshold * 100)))
            SaveImage(search_area, prefix="failed_floor_check")
            SaveImage(screenshot, prefix="failed_floor_check_full")

        return False
    def CheckIf_fastForwardOff(screenImage):
        position = [240,1490]
        template =  LoadTemplateImage(f"fastforward_off")
        screenshot =  screenImage
        cropped = screenshot[position[1]-50:position[1]+50, position[0]-50:position[0]+50]
        
        result = cv2.matchTemplate(cropped, template, cv2.TM_CCOEFF_NORMED)
        underscore, max_val, underscore, max_loc = cv2.minMaxLoc(result)
        threshold = 0.80
        pos=[position[0]+max_loc[0] - cropped.shape[1]//2, position[1]+max_loc[1] -cropped.shape[0]//2]

        if max_val > threshold:
            logger.info(_("快进未开启, 即将开启.{a}".format(a=pos)))
            return pos
        return None
    def Press(pos):
        if pos!=None:
            DeviceShell(f"input tap {pos[0]} {pos[1]}")
            return True
        return False
    def PressReturn():
        DeviceShell("input keyevent KEYCODE_BACK")
    def WrapImage(image,r,g,b):
        scn_b = image * np.array([b, g, r])
        return np.clip(scn_b, 0, 255).astype(np.uint8)
    def MinusImage(image,r,g,b):
        scn_b = image - np.array([b, g, r])
        return np.clip(scn_b, 0, 255).astype(np.uint8)
    TITLE_TAP_WAIT = 45 # Seconds to wait for the login after tapping "Tap to Start" before tapping again.
    def IsTitleLoading(scn):
        """True while the title page shows its loading bar ("The Abyss is readying to open... 100.00%") at the bottom.
        The bar is a thin bright line, so rows around it are compared with the bar rows; the "Tap to Start" page has
        a dark background there."""
        gray = cv2.cvtColor(scn, cv2.COLOR_BGR2GRAY).astype(float)
        bar = gray[1430:1438, 150:740].mean(axis=0)
        around = (gray[1414:1422, 150:740].mean(axis=0) + gray[1446:1454, 150:740].mean(axis=0)) / 2
        return ((bar - around) > 60).mean() > 0.1
    def IsDisclaimerPage(scn):
        """True on the disclaimer page that follows a game launch ("Attention - This story is fictional...").
        The page has two long thin horizontal divider lines exactly 372 pixels apart on a dark gradient, in every
        game language, so the text itself is not needed (a text template only works for one language)."""
        gray = cv2.cvtColor(scn, cv2.COLOR_BGR2GRAY)
        # A divider row is bright over most of the width. 60 also catches the page while it is still fading in.
        rows = set(np.nonzero((gray[400:1100, 140:760] > 60).mean(axis=1) > 0.85)[0])
        starts = sorted(y for y in rows if y - 1 not in rows)
        return gray.mean() < 70 and len(starts) == 2 and abs(starts[1] - starts[0] - 372) <= 6
    def IsReturnToTitleDialog(scn):
        """True on the one-button dialog that sends the game back to the title page: connection lost, session expired,
        language changed on another device. It can come up on any screen, so only the dialog frame itself is looked at:
        bright full-width border lines about 380 px apart (y 610 and 990) and a single button in the middle of the frame.
        The wording differs per language, the frame and the button position do not."""
        gray = cv2.cvtColor(scn, cv2.COLOR_BGR2GRAY).astype(float)
        def borderLine(y0, y1, inside0, inside1):
            return ((gray[y0:y1].max(axis=0) - gray[inside0:inside1].mean(axis=0)) > 25).mean() > 0.8
        if not (borderLine(606, 614, 616, 624) and borderLine(986, 994, 972, 982)):
            return False
        # A two-button dialog has a button where the sides are compared, so it does not match.
        row = gray[870:925]
        centre = row[:, 340:560].mean()
        return centre > row[:, 60:300].mean() + 35 and centre > row[:, 600:840].mean() + 35
    def TryPressRetry(scn):
        if Press(CheckIf(scn,"startdownload")):
            logger.info(_("开始下载……"))
            return True
        if Press(CheckIf(scn,"retry")):
            logger.info(_("发现并点击了\"重试\". 你遇到了网络波动."))
            runtimeContext.record_special_event(_("网络波动"))
            return True
        if pos:=(CheckIf(scn,"retry_blank")):
            Press([pos[0], pos[1]+103])
            logger.info(_("发现并点击了\"重试\". 你遇到了网络波动."))
            runtimeContext.record_special_event(_("网络波动"))
            return True
        # After a game launch the disclaimer page ("Attention - This story is fictional...") stays on screen
        # until it is tapped, then the title page follows. Without this the bot just keeps re-checking the screen.
        if IsDisclaimerPage(scn):
            Press([450,800])
            logger.info(_("发现开场免责声明画面, 点击进入下一页."))
            runtimeContext.record_special_event(_("点击开场画面"))
            Sleep(1)
            return True
        if IsReturnToTitleDialog(scn):
            Press([449,897])
            logger.info(_("发现需要返回标题画面的提示(断线/登录过期等), 点击按钮."))
            runtimeContext.record_special_event(_("网络波动"))
            Sleep(2)
            return True
        # The title page ("Tap to Start") shows three small icons (mail, settings, bell) in the top-left corner
        # that appear on no other page. Matching them is much more reliable than matching the "Tap to Start" text,
        # whose background keeps moving: the text template only scored 0.2 to 0.5 against the real title page.
        if CheckIf(scn,"titleIcons",[[0,0,200,400]]):
            # A loading bar at the bottom means the game is still working (an update download can take very long),
            # so wait for it without any time limit. After a tap the login takes 25-35 seconds with the title page
            # still on screen, so tap once and give it TITLE_TAP_WAIT seconds instead of tapping every few seconds.
            if IsTitleLoading(scn) or time.time() - runtimeContext._TITLE_TAP_TIME < TITLE_TAP_WAIT:
                Sleep(2)
                return True
            Press([450,800])
            runtimeContext._TITLE_TAP_TIME = time.time()
            logger.info(_("发现开场\"Tap to Start\"画面, 点击进入游戏."))
            runtimeContext.record_special_event(_("点击开场画面"))
            Sleep(1)
            return True
        runtimeContext._TITLE_TAP_TIME = 0 # The title page is gone, so the next one is a new launch.
        return False
    ##################################################################
    def _is_coord(x):
        return (isinstance(x, (list, tuple))
                and len(x) == 2
                and all(isinstance(v, (int, float)) for v in x))
    def FindCoordsOrElseExecuteFallbackAndWait(targetPattern, fallback, waitTime, SAVEIMAGE = False):
        for not_used in range(setting.MAX_TRY_LIMIT):
            if GlobalStopEvent.is_set():
                raise StopRequested()
            
            scn = ScreenShot()
            if SAVEIMAGE:
                SaveImage(scn, prefix="FCOEEFnW")

            # FindCoords
            patterns = targetPattern if isinstance(targetPattern, (list, tuple)) else (targetPattern,)
            for pattern in patterns:
                if pattern.startswith("combatActive"):
                    p = StateCombatCheck(scn)
                else:
                    p = CheckIf(scn, pattern)
                if p:
                    return p

            # OrElse
            if TryPressRetry(scn):
                Sleep(1)
                continue
            if Press(CheckIf_fastForwardOff(scn)):
                Sleep(1)
                continue

            # Execute fallback
            if fallback:
                if isinstance(fallback, str) or _is_coord(fallback):
                    actions = [fallback]
                elif isinstance(fallback, (list, tuple)):
                    actions = list(fallback)
                else:
                    logger.error(_("错误: 非法的目标."))
                    GlobalStopEvent.set()
                    return None

                for p in actions:
                    if isinstance(p, str):
                        if p.lower() == "return":
                            PressReturn()
                        elif p.startswith("input swipe"):
                            DeviceShell(p)
                        else:
                            Press(CheckIf(scn, p))
                            Sleep(0.2)
                    elif _is_coord(p):
                        t = time.time()
                        Press(p)
                        if (waittime := time.time() - t) < 0.1:
                            Sleep(0.1 - waittime)
                    else:
                        logger.error(_("错误: 非法的目标{a}.".format(a=p)))
                        GlobalStopEvent.set()
                        return None
                    
            # And Wait
            Sleep(waitTime)

        logger.info(_("{a}次截图依旧没有找到目标{b}, 疑似卡死. 重启游戏.".format(
            a=setting.MAX_TRY_LIMIT, b=targetPattern)))
        Sleep(1)
        restartGame()
        return None
    MAX_RESTARTS_WITHOUT_PROGRESS = 5 # Restarts in a row, without a state change or a finished target in between, before the bot stops.
    GAME_PACKAGE = "jp.co.drecom.wizardry.daphne"
    def restartGame(skip_screenshot = False, force_restart_EMU = False):
        nonlocal runtimeContext
        runtimeContext.record_special_event(_("重启游戏"))
        runtimeContext._COMBATSPD = False # 重启会重置2倍速, 所以重置标识符以便重新打开.
        runtimeContext._TIME_CHEST = 0
        runtimeContext._TIME_COMBAT = 0 # 因为重启了, 所以清空战斗和宝箱计时器.
        runtimeContext._ZOOMWORLDMAP = False
        runtimeContext._BYPASSAFTERRESTART = False

        # 重新装载战斗策略
        ReloadStrategy()

        # 保存重启前截图作为备份
        if not skip_screenshot:
            logger.info(_("进行重启前截图..."))
            SaveImage(ScreenShot())

        package_name = GAME_PACKAGE

        # A restart that does not lead anywhere repeats forever (e.g. a "new version available" dialog whose button
        # opens the store, so every launch ends the same way). Give up and stop instead of spinning.
        runtimeContext._RESTARTS_WITHOUT_PROGRESS += 1
        if runtimeContext._RESTARTS_WITHOUT_PROGRESS > MAX_RESTARTS_WITHOUT_PROGRESS:
            logger.error(_("连续重启游戏{a}次仍无法恢复, 停止脚本. 请检查游戏状态(例如是否需要更新游戏).".format(a=runtimeContext._RESTARTS_WITHOUT_PROGRESS - 1)), summary=True)
            GlobalStopEvent.set()
            raise StopRequested()

        runtimeContext._CRASHCOUNTER +=1
        logger.info(_("崩溃计数: {a}\n崩溃计数超过{b}次后会重启模拟器.".format(a=runtimeContext._CRASHCOUNTER, b=setting.MAX_CRASH_LIMIT)))
        if runtimeContext._CRASHCOUNTER > setting.MAX_CRASH_LIMIT:
            runtimeContext._CRASHCOUNTER = 0
            force_restart_EMU = True

        if force_restart_EMU:
            CheckAndRecoverDevice(setting, runtimeContext, FORCE_RESTART_EMU=True)
            Sleep(5)

        DeviceShell("logcat -c")
        mainAct = DeviceShell(f"cmd package resolve-activity --brief {package_name}").strip().split("\n")[-1]
        DeviceShell(f"am force-stop {package_name}")
        logger.info(_("巫术, 启动!"))
        logger.debug(DeviceShell(f"am start -n {mainAct}"))
        Sleep(setting.STARTUP_WAIT_TIME)
        logs = DeviceShell("logcat -d | grep -i \"unable to initialize.*graphics api\"")
        if logs.strip():
            logger.error(_("检测到崩溃日志, 暂时不重启模拟器.{a}".format(a=logs)))
            # restartGame(skip_screenshot = False, force_restart_EMU = True)

        raise RestartSignal()
    GO_CAPITAL_AFTER_RESTARTS = 2 # Game restarts in a row without progress before the bot goes back to the capital.
    def IsBlackFrame(img):
        # Loading and transition frames are almost all black; they say nothing about the screen, so they are not used.
        return img is None or float(np.mean(img)) < 8
    def ScreenChanged(before, after):
        """True/False when both frames are usable, None when either one is a black frame (no evidence either way)."""
        if IsBlackFrame(before) or IsBlackFrame(after):
            return None
        # Water ripples and the bobber move a little on the same screen, so count only the pixels that really changed.
        changed = cv2.absdiff(before, after).max(axis=2) > 60
        return float(np.mean(changed)) > 0.05
    def PressUnknownScreen(before):
        """The screen was not recognised: tap (1,1), then the back key. Each step is checked by comparing the screen
        before and after. Returns False only when the step was shown to have no effect; a black frame does not count."""
        for label, action in [("tap (1,1)", lambda: Press([1,1])), ("KEYCODE_BACK", PressReturn)]:
            action()
            Sleep(3)
            after = ScreenShot()
            changed = ScreenChanged(before, after)
            if changed is None:
                logger.info(_("{a} 之后是黑屏, 不计入判断.".format(a=label)))
                return True
            if changed:
                logger.info(_("{a} 之后画面有变化.".format(a=label)))
                return True
            logger.info(_("{a} 之后画面没有反应.".format(a=label)))
            before = after
        return False
    def GoToCapital(any_town=False):
        """Brings the character to the capital town from whatever screen the game is on, one screen at a time:
        title page, dungeon, Harken menu, outskirts list, another town (through the world map) or the world map itself.
        With any_town=True it stops at the first town screen instead of travelling on to the capital."""
        cities = ["City_RoyalCityLuknalia","City_fortress","City_DHI","City_portTownGrandLegion"]
        for underscore in range(40):
            if GlobalStopEvent.is_set():
                raise StopRequested()
            scn = ScreenShot()
            if TryPressRetry(scn):
                Sleep(5)
                continue
            if StateCombatCheck(scn):
                # A fight is on: play it out with the normal combat step (it handles one round per call).
                logger.info(_("战斗中, 先打完这场战斗."))
                for underscore in range(200):
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    StateCombat()
                    if not StateCombatCheck(ScreenShot()):
                        break
                continue
            if CheckIf(scn, "chestFlag") or CheckIf(scn, "whowillopenit"):
                StateChest()
                continue
            if Press(CheckIf(scn, "RiseAgain")):
                RiseAgainReset(reason = "combat")
                continue
            if pos := CheckIf(scn, "openworldmap"):
                # Just left a cave: the quest's own return-to-town flow (_RTT) knows the way, else open the world map.
                if quest._RTT:
                    TeleportFromDungeonToCity(*quest._RTT)
                else:
                    Press(pos)
                    Sleep(3)
                continue
            if pos := CheckIf(scn, "dungFlag"):
                # In a dungeon: this icon walks to the Harken, or to the entrance of the floor above, which is the best
                # way out. It sits at the top right on the dungeon view and at the bottom toolbar on the full map, so press
                # it where it was found. Wait for the walk to end; at the Harken the buttons below take over.
                Press(pos)
                StateMoving_CheckStop("exit")
                continue
            if pos := CheckIf(scn, "fishing/quit") or CheckIf(scn, "fishing/striking"):
                # Still on the fishing screen (e.g. the game was left at the lake): leave it the same way the farm does.
                # The idle screen has the quit button, a cast line in the water has the round X instead.
                Press(pos)
                Sleep(4)
                continue
            if pos := CheckIf(scn, "Inn"):
                if any_town:
                    return True
                # The capital lays its Inn label out at the top left; the fortress town has it lower, other towns elsewhere.
                if pos[0] < 300 and pos[1] < 750:
                    logger.info(_("已在王都."))
                    return True
                Press(CheckIf(scn, "intoWorldMap"))
                Sleep(4)
                continue
            if CheckIf(scn, "worldmapflag"):
                if not CheckIf(scn, cities[0]):
                    SwipeWorldMapUntilVisible(cities[0], None, [550,1])
                    scn = ScreenShot()
                if pos := CheckIf(scn, cities[0]):
                    Press(pos)
                    Sleep(12)
                    Press([450,800])
                Sleep(2)
                continue
            for target in ["returntotown", "returntotown_DH", "returnText", "leaveDung", "blessing", "noProblem"]:
                if pos := CheckIf(scn, target):
                    Press(pos)
                    break
            else:
                PressUnknownScreen(scn)
            Sleep(4)
        return False
    START_LOCATION_ATTEMPTS = 3 # Tries to reach the quest's start location from a town before the farm gives up.
    def GoToQuestStartLocation():
        """Runs once before any task: get to a town (from whatever screen the game is on), then to the quest's start location.
        If that fails, go back to a town and start the whole sequence again; after the last attempt the farm stops with an error."""
        for attempt in range(1, START_LOCATION_ATTEMPTS + 1):
            if GlobalStopEvent.is_set():
                raise StopRequested()
            if not GoToCapital(any_town=True):
                logger.error(_("没能回到城镇 (第{a}次).".format(a=attempt)))
                continue
            if not quest._START:
                return
            logger.info(_("前往任务的出发地点: {a}.".format(a=quest._START)))
            TeleportFromCityToWorldLocation(quest._START, "input swipe 450 150 500 150")
            return
        raise RuntimeError(_("无法前往任务的出发地点 {a}, 已停止.".format(a=quest._START)))
    def GoToCapitalSafely():
        # A recovery that fails (e.g. templates missing for another game language) must not stop the farm.
        try:
            logger.info(_("连续多次重启仍无法继续, 先回王都再重来."))
            runtimeContext.record_special_event(_("回王都"))
            if not GoToCapital():
                logger.info(_("没能回到王都, 照常继续."))
        except (RestartSignal, StopRequested):
            raise
        except Exception as e:
            logger.error(_("回王都出错, 已跳过: {a}".format(a=e)))
    class RestartSignal(Exception):
        pass
    def RestartableSequenceExecution(*operations):
        while True:
            if GlobalStopEvent.is_set():
                raise StopRequested()
            try:
                for op in operations:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    op()
                return
            except RestartSignal:
                if GlobalStopEvent.is_set():
                    raise StopRequested()
                logger.info(_("任务进度重置中..."))
                if (not runtimeContext._GO_CAPITAL_TRIED) and runtimeContext._RESTARTS_WITHOUT_PROGRESS >= GO_CAPITAL_AFTER_RESTARTS:
                    # Matching keeps failing and the game keeps restarting: the character is probably somewhere the quest
                    # does not expect. Checked once per run, never again once the laps are looping.
                    runtimeContext._GO_CAPITAL_TRIED = True
                    GoToCapitalSafely()
                continue
    ##################################################################
    def ReloadStrategy():
        # 会在每次重启游戏和角色死亡后重置策略.
        # 根据面板设置, 可以有额外的重启要求.
        nonlocal runtimeContext, setting

        logger.info(_("重置战斗策略."))

        # 如果不是特定任务配置，使用默认的全局策略
        if not setting.TASK_SPECIFIC_CONFIG:
            strategy_key = setting.DEFAULT_OVERALL_STRATEGY or "全自动战斗"
        else:
            overall = setting.TASK_POINT_STRATEGY.get("overall_strategy", "")
            if overall == "自定义任务点策略":
                task_step_idx = getattr(runtimeContext, 'TASK_STEP_INDEX', 0)
                strategy_key = setting.TASK_POINT_STRATEGY.get("task_point", {}).get(str(task_step_idx), "")
            else:
                strategy_key = overall

        # 直接从 setting.STRATEGY 原始列表中查找匹配项并深拷贝
        target_dict = None
        for d in setting.STRATEGY:
            if d.get("group_name") == strategy_key:
                target_dict = d
                break

        if target_dict is not None:
            runtimeContext.CURRENT_STRATEGY = copy.deepcopy(target_dict)
            logger.debug(_("策略已重置为: {a}").format(a=strategy_key))
        else:
            runtimeContext.CURRENT_STRATEGY = {}
            logger.error(_("无法获取当前策略，将降级为全自动战斗。"))
    ##################################################################
    class State(Enum):
        Dungeon = "dungeon"
        Inn = "inn"
        EoT = "edge of Town"
        Quit = "quit"
    class DungeonState(Enum):
        Dungeon = "dungeon"
        Map = "map"
        Chest = "chest"
        Combat = "combat"
        Quit = "quit"
    def ShouldEmulatorRestart():
        """是否到了定时强制重启模拟器的时间点."""
        interval = setting.MAXIMUM_TIME_INTERVALS_BETWEEN_RESTARTING_EMU
        if not interval or interval <= 0:
            return False
        last = runtimeContext.RESTART_EMU_TIMESTAMP
        return last is not None and (time.time() - last >= interval * 3600)
    def GetDailyMissionReward():
        FindCoordsOrElseExecuteFallbackAndWait("Inn",["return","leave"],1)
        position = None
        if pos:=CheckIf(ScreenShot(),"daily/notice_mission",[[870, 1045, 10, 10]]):
            position = pos
        if pos:=CheckIf(ScreenShot(),"daily/notice_mission",[[719, 1471, 10, 10]]):
            position = pos

        if position is not None:
            FindCoordsOrElseExecuteFallbackAndWait("daily/mission",[position],1)
            while pos:=CheckIf(ScreenShot(),"daily/notice_mission_large",[[801, 630, 17, 17]]):
                Press(pos)
                Sleep(3)
                FindCoordsOrElseExecuteFallbackAndWait("daily/mission",[1,1],1)
        FindCoordsOrElseExecuteFallbackAndWait("Inn",["return","leave"],1)

    def RestIntervalReached():
        """True when the number of finished rounds is a multiple of REST_INTERVEL: 1 rests after every round,
        0 never rests between rounds. The one place that decides the rest interval; the rest at the start of a
        run is done by StateInn(force_rest=True), not by this."""
        if setting.REST_INTERVEL <= 0:
            return False
        return runtimeContext._COUNTERDUNG % setting.REST_INTERVEL == 0
    def ShouldGetDailySupply():
        """是否到了领取补给的时间点."""
        if not setting.GET_DAILY_SUPPLY:
            return False
        utc9_ts = time.time() + 9 * 3600
        today = int(utc9_ts // 86400)
        return getattr(ShouldGetDailySupply, "_last_day", None) != today
    
    def GetDailySupply():
        def _get_daily_supply():
            FindCoordsOrElseExecuteFallbackAndWait("Edit",["guild",[1,1]],1)
            if pos:=CheckIf(ScreenShot(),"daily/notice",[[176, 941, 19, 19]]):
                FindCoordsOrElseExecuteFallbackAndWait("daily/supply",[pos],1)
                if pos1:=CheckIf(ScreenShot(),"daily/notice",[[282, 732, 19, 19]]):
                    Press(pos1)
                    _get_daily_supply()
                if pos2:=CheckIf(ScreenShot(),"daily/notice",[[282, 860, 19, 19]]):
                    Press(pos2)
                    _get_daily_supply()
            else:
                logger.info(_("每日补给已领取完毕."))
        RestartableSequenceExecution(
            lambda: _get_daily_supply(),
            lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["return","leave"],1),
            )
        
        utc9_ts = time.time() + 9 * 3600
        today = int(utc9_ts // 86400)
        ShouldGetDailySupply._last_day = today
        
    def ShouldReassembleParty():
        """是否到了定时重置队伍的时间点."""
        if not setting.RE_ASSEMBLE_PARTY:
            return False
        interval = max(setting.RE_ASSEMBLE_PARTY_INTERVAL, 1)
        period = int(runtimeContext._TOTALTIME // (interval * 3600))
        # 计算当前和上次重置是否位于同一个时间间隔内, 如果不在同一个间隔, 那么需要重置.
        return runtimeContext.REASSEMBLE_PARTY_PERIOD_INDEX != period
    def ReassembleParty(partyName = None):
        logger.info(_("必须重新集结队伍..."))

        if not partyName:
            RestartableSequenceExecution(
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("PartyManagementTitle",["PartyManagement","Edit","guild",[1,1]],1),
                        lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("ok",[[137,290],"AssembleParty"],1)),
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["return","leave"],1)
                )
        else:
            RestartableSequenceExecution(
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("PartyManagementTitle",["PartyManagement","Edit","guild",[1,1]],1),
                        lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("ok",[partyName,"AssembleParty"],1)),
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["return","leave"],1)
                            )

    def BeginRound():
        """A new round starts. It is counted in _COUNTERDUNG only once a chest or a combat happens in it."""
        runtimeContext._MEET_CHEST_OR_COMBAT = False
    def MarkChestOrCombat():
        """A chest or a combat happened: count the round the first time this is called in it."""
        if not runtimeContext._MEET_CHEST_OR_COMBAT:
            runtimeContext._MEET_CHEST_OR_COMBAT = True
            runtimeContext._COUNTERDUNG += 1
    def DungeonCompletionCounter():
        nonlocal runtimeContext
        BeginRound()

        if runtimeContext._LAPTIME!= 0:
            runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + time.time() - runtimeContext._LAPTIME
            summary_text = _("已完成{a}次\"{b}\"地下城.\n总计{c}秒.上次用时:{d}秒.\n".format(a=runtimeContext._COUNTERDUNG, b=setting.FARM_TARGET_TEXT, c=round(runtimeContext._TOTALTIME,2), d=round(time.time()-runtimeContext._LAPTIME,2)))
            if runtimeContext._COUNTERCHEST > 0:
                summary_text += f"箱子效率{round(runtimeContext._TOTALTIME/runtimeContext._COUNTERCHEST,2)}秒/箱.\n累计开箱{runtimeContext._COUNTERCHEST}次,开箱平均耗时{round(runtimeContext._TIME_CHEST_TOTAL/runtimeContext._COUNTERCHEST,2)}秒.\n"
            if runtimeContext._COUNTERCOMBAT > 0:
                summary_text += _("累计战斗{a}次.战斗平均用时{b}秒.".format(a=runtimeContext._COUNTERCOMBAT, b=round(runtimeContext._TIME_COMBAT_TOTAL/runtimeContext._COUNTERCOMBAT,2)))
        else:
            summary_text = _("已完成{a}次\"{b}\"地下城.\n总计{c}秒.\n".format(
                a=runtimeContext._COUNTERDUNG,
                b=setting.FARM_TARGET_TEXT,
                c=round(runtimeContext._TOTALTIME, 2)))

        logger.info(
            "{b}".format(b=summary_text),
            summary=True,
            summary_data=DefaultSummaryDict(),
            summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
        )
        # 圈数计时器
        runtimeContext._LAPTIME = time.time()

        # "本次执行完毕后停止": 在一轮任务结束时设置全局停止事件.
        if StopAfterRunEvent.is_set():
            logger.info(_("本次执行完毕, 按设置停止任务."))
            GlobalStopEvent.set()

    def DefaultSummaryDict():
        return {
                "total_time": round(runtimeContext._TOTALTIME, 2),
                "complete_times": runtimeContext._COUNTERDUNG,
                "col_2_text": _("宝箱"),
                "col_2_counter": runtimeContext._COUNTERCHEST,
                "col_2_total_time": round(runtimeContext._TOTALTIME, 2),
                "col_3_text": _("战斗"),
                "col_3_counter": runtimeContext._COUNTERCOMBAT,
                "col_3_total_time": round(runtimeContext._TIME_COMBAT_TOTAL, 2),
            }

    # World map search. The map opens wherever it was left (e.g. at Deepsnow after a trip there), so the start point
    # can be anywhere. The search first drags the map into its top-right corner, where it stops moving whatever the
    # start was, then sweeps it in a serpentine: left to the edge, one step down, right to the edge, one step down, and
    # so on to the bottom edge. The target template is checked after every drag, so the sweep only gets the target
    # on screen and the template decides. Drags are slow (1000 ms): the map then moves about 1.4 times the finger
    # distance and does not coast, so each step overlaps the previous view and no label is skipped.
    WORLDMAP_LOCATIONS = DATABASE["worldMap"]["locations"] # Known views of each location, see resources/database.json.
    WORLDMAP_SCAN = DATABASE["worldMap"]["scan"] # Drag commands and limits, see resources/database.json.
    WORLDMAP_CORNER_DRAG = WORLDMAP_SCAN["cornerDrag"] # Finger left and down: the view moves to the top-right.
    WORLDMAP_DRAG_LEFT = WORLDMAP_SCAN["dragLeft"] # Finger right: the view moves left.
    WORLDMAP_DRAG_RIGHT = WORLDMAP_SCAN["dragRight"]
    WORLDMAP_DRAG_DOWN = WORLDMAP_SCAN["dragDown"] # Finger up: the view moves down, about 2/3 of the screen.
    WORLDMAP_SETTLE = WORLDMAP_SCAN["settleSeconds"] # Seconds the map needs to stop after a drag.
    WORLDMAP_MAX_DRAGS = WORLDMAP_SCAN["maxDragsPerRow"] # The whole map is about 6 drags wide.
    WORLDMAP_MAX_ROWS = WORLDMAP_SCAN["maxRows"] # The whole map is about 3 rows tall.
    WORLDMAP_STILL_DIFF = WORLDMAP_SCAN["stillDiff"] # Mean gray difference below which two screenshots count as the same view.
    def SwipeWorldMapUntilVisible(target, swipe, press_any_key):
        """Brings the target on screen with the corner-and-serpentine sweep described above. The swipe and
        press_any_key arguments are kept for the callers' signature; the sweep does not depend on the start point."""
        def visible():
            scn = ScreenShot()
            return bool(CheckIf(scn, target) or CheckIf(scn, "openworldmap") or CheckIf(scn, "dungflag"))
        def small(scn):
            return cv2.resize(cv2.cvtColor(scn, cv2.COLOR_BGR2GRAY), (90, 160)).astype(int)
        def drag(cmd):
            """Drags once. Returns True when the view did not move, i.e. an edge of the map stopped it."""
            before = small(ScreenShot())
            DeviceShell(cmd)
            Sleep(WORLDMAP_SETTLE)
            return float(np.abs(before - small(ScreenShot())).mean()) < WORLDMAP_STILL_DIFF
        def corner():
            """Drags into the top-right corner. Returns True when the target showed up on the way."""
            for underscore in range(WORLDMAP_MAX_DRAGS):
                stopped = drag(WORLDMAP_CORNER_DRAG)
                if visible():
                    return True
                if stopped:
                    break
            return False
        if visible():
            return
        if corner():
            return
        # The table in resources/database.json says which grid square of the map shows the target, as [row, col] counted
        # from the corner: go there directly. If the template is not on that view, the sweep below runs as before.
        known = [l for l in WORLDMAP_LOCATIONS if l.get("template") == target and l.get("grid")]
        if known:
            row, col = known[0]["grid"]
            logger.info(_("世界地图: 按表直接前往第{a}行第{b}列.").format(a=row, b=col))
            for underscore in range(col):
                drag(WORLDMAP_DRAG_LEFT)
                if visible():
                    return
            for underscore in range(row - 1):
                drag(WORLDMAP_DRAG_DOWN)
                if visible():
                    return
            logger.info(_("按表没有找到目标, 改为扫描整张地图."))
            if corner():
                return
        horizontal = WORLDMAP_DRAG_LEFT
        for underscore in range(WORLDMAP_MAX_ROWS):
            for underscore2 in range(WORLDMAP_MAX_DRAGS):
                stopped = drag(horizontal)
                if visible():
                    return
                if stopped:
                    break
            stopped = drag(WORLDMAP_DRAG_DOWN)
            if visible():
                return
            if stopped:
                break
            horizontal = WORLDMAP_DRAG_RIGHT if horizontal == WORLDMAP_DRAG_LEFT else WORLDMAP_DRAG_LEFT
        logger.info(_("世界地图上没找到目标, 已从右上角扫描完整张地图."))
    def TeleportFromCityToWorldLocation(target, swipe, press_any_key = [550,1]):
        nonlocal runtimeContext
        FindCoordsOrElseExecuteFallbackAndWait(["intoWorldMap","dungFlag","worldmapflag","openworldmap"],["startdownload","closePartyInfo","closePartyInfo_fortress","closePartyInfo_waterway",[1,1]],1)
        
        if CheckIf(scn:=ScreenShot(), "dungFlag",[[833-50, 287-50,100,100]]):
            # 如果已经在副本里了 直接结束.
            # 因为该函数预设了是从城市开始的.
            return
        
        if CheckIf(scn, "openworldmap"):
            # 如果已经进入了洞窟, 直接结束.
            # 因为这是无战斗无宝箱然后重新尝试的情况.
            return
        
        if Press(CheckIf(scn,"intoWorldMap")):
            # 如果在城市, 尝试进入世界地图
            Sleep(0.5)
            FindCoordsOrElseExecuteFallbackAndWait("worldmapflag","intoWorldMap",1)
        elif CheckIf(scn,"worldmapflag"):
            # 如果在世界地图, 下一步.
            pass

        # 往下都是确保了现在能看见"worldmapflag", 并尝试看见"target"
        Sleep(0.5)
        if not runtimeContext._ZOOMWORLDMAP:
            for underscore in range(3):
                Press([100,1500])
                Sleep(0.5)
            Press([250,1500])
            runtimeContext._ZOOMWORLDMAP = True
        Sleep(1)
        SwipeWorldMapUntilVisible(target, swipe, press_any_key)
        pos = FindCoordsOrElseExecuteFallbackAndWait([target,"openworldmap", "dungflag"],[swipe,press_any_key],1)

        if CheckIf(scn:=ScreenShot(), "dungflag"):
            # 在特别罕见的情况下会出现这种情况. 已经在副本里了 直接结束.
            return

        # 现在已经确保了可以看见target, 那么确保可以点击成功
        Sleep(1)
        Press(pos)
        Sleep(1)
        FindCoordsOrElseExecuteFallbackAndWait(["Inn","openworldmap","dungFlag"],[target,press_any_key],1)
    
    def TeleportFromDungeonToCity(target, swipe=None, press_any_key = [550,1]):
        nonlocal runtimeContext
        if Path(target).name.startswith("EVENT_"):
            FindCoordsOrElseExecuteFallbackAndWait("Inn", [[1,1],"worldmapflag","EVENT",target],2)
            return

        logger.info(_("离开地下城, 回程"))
        FindCoordsOrElseExecuteFallbackAndWait(["dungFlag","worldmapflag","openworldmap","startdownload"],"openworldmap",1)
        scn = ScreenShot()

        if Press(CheckIf(scn, "openworldmap")):
            pass
        elif CheckIf(scn,"worldmapflag"):
            # 如果在世界地图, 下一步.
            pass

        # 往下都是确保了现在能看见"worldmapflag", 并尝试看见"target"
        Sleep(0.5)
        if not runtimeContext._ZOOMWORLDMAP:
            for underscore in range(3):
                Press([100,1500])
                Sleep(0.5)
            Press([250,1500])
            runtimeContext._ZOOMWORLDMAP = True
        SwipeWorldMapUntilVisible(target, swipe, press_any_key)
        pos = FindCoordsOrElseExecuteFallbackAndWait(target,[swipe,press_any_key],1)

        # 现在已经确保了可以看见target, 那么确保可以点击成功
        Sleep(1)
        Press(pos)
        Sleep(1)
        FindCoordsOrElseExecuteFallbackAndWait(["Inn","openworldmap","dungFlag"],[target,press_any_key],1)
        
    def CursedWheelTimeLeap(target="GhostsOfYore", CSC_symbol=None,CSC_setting = None, chapter = "cursedwheel_impregnableFortress"):
        # CSC_symbol: 是否开启因果? 如果开启因果, 将用这个作为是否点开ui的检查标识
        # CSC_setting: 默认会先选择不接所有任务. 这个列表中储存的是想要打开的因果.
        # 其中的RGB用于缩放颜色维度, 以增加识别的可靠性.
        if setting.ACTIVE_CSC == False:
            logger.info(_("因为面板设置, 跳过了调整因果."))
            CSC_symbol = None

        logger.info(_("开始时间跳跃, 本次跳跃目标:{a}".format(a=target)))

        # 调整条目以找到跳跃目标
        FindCoordsOrElseExecuteFallbackAndWait(["cursedWheelTitle","accept_death_cursedWheel_timeLeap"],["cursedWheel","ruins","startdownload",[1,1]],1)
        Sleep(2)
        if Press(CheckIf(ScreenShot(),target)):
            Sleep(2)
            Press(CheckIf(ScreenShot(),"leap"))
            Sleep(2)
            if not CheckIf(ScreenShot(),"leap"):
                return

        # 翻页
        for underscore in range(10):
            Press([105,230])
            Sleep(0.5)
        Press(FindCoordsOrElseExecuteFallbackAndWait(chapter,["cursedWheelTapRight","cursedWheel",[1,1]],1))
        if not Press(CheckIf(ScreenShot(),target)):
            DeviceShell(f"input swipe 450 1200 450 200")
            Sleep(2)
            DeviceShell(f"input swipe 450 1200 450 200")
            Sleep(2)
            DeviceShell(f"input swipe 450 1200 450 200")
            Sleep(2)
            Press(FindCoordsOrElseExecuteFallbackAndWait(target,"input swipe 50 1200 50 1300",1))
        Sleep(1)

        # 跳跃前尝试调整因果
        while CheckIf(ScreenShot(), "leap"):
            if CSC_symbol != None:
                FindCoordsOrElseExecuteFallbackAndWait(CSC_symbol,"CSC",1)
                last_scn = CutRoI(ScreenShot(), [[77,349,757,1068]])
                # 先关闭所有因果
                while 1:
                    Press(CheckIf(WrapImage(ScreenShot(),2,0,0),"didnottakethequest"))
                    DeviceShell(f"input swipe 150 500 150 400")
                    Sleep(1)
                    scn = CutRoI(ScreenShot(), [[77,349,757,1068]])
                    logger.debug(f"因果: 滑动后的截图误差={cv2.absdiff(scn, last_scn).mean()/255:.6f}")
                    if cv2.absdiff(scn, last_scn).mean()/255 < 0.006:
                        break
                    else:
                        last_scn = scn
                # 然后调整每个因果
                if CSC_setting!=None:
                    last_scn = CutRoI(ScreenShot(), [[77,349,757,1068]])
                    while 1:
                        for option, r, g, b in CSC_setting:
                            Press(CheckIf(WrapImage(ScreenShot(),r,g,b),option))
                            Sleep(1)
                        DeviceShell(f"input swipe 150 400 150 500")
                        Sleep(1)
                        scn = CutRoI(ScreenShot(), [[77,349,757,1068]])
                        logger.debug(f"因果: 滑动后的截图误差={cv2.absdiff(scn, last_scn).mean()/255:.6f}")
                        if cv2.absdiff(scn, last_scn).mean()/255 < 0.006:
                            break
                        else:
                            last_scn = scn
                PressReturn()
                Sleep(0.5)
            Press(CheckIf(ScreenShot(),"leap"))
            Sleep(2)
            Press(CheckIf(ScreenShot(),target))

    def RiseAgainReset(reason):
        nonlocal runtimeContext
        runtimeContext.record_special_event(_("面具死亡"))
        runtimeContext._SUICIDE = False # 死了 自杀成功 设置为false
        runtimeContext._RECOVERAFTERREZ = True
        if reason == "chest":
            runtimeContext._COUNTERCHEST -=1
        else:
            runtimeContext._COUNTERCOMBAT -=1
        logger.info(_("快快请起."))
        Press([450,750])
        Sleep(10)

        ReloadStrategy()

        return 
    def ChangeQuest(target):
        """切换到任务 target.

        target: 目标任务名, 即 FARM_TARGET(例如 "7000G" / "fishing" / "ffxi-org", 或某个地下城任务名).
        本函数不返回: 抛出 SystemExit 结束当前任务线程, 由 main.py 以新目标重新启动任务.
        """
        logger.info(_("准备切换到任务\"{a}\".".format(a=target)), summary=True)
        setting._MSGQUEUE.put(("switch_quest", target))
        raise SystemExit
    ##################################################################
    # Game language module. When the text language of the game differs from LANGUAGE_GAME the text templates cannot be
    # found, so the bot changes it in the game: party panel arrow, gear, "Select language", text dropdown, language,
    # OK, confirm. The confirm logs out and the game goes back to the login pages, which the bot already handles.
    # The menus and the order of the dropdown (Japanese, English, Simplified, Traditional, Korean) are the same in every
    # game language, so everything is tapped at fixed positions of the 900x1600 screen. Only the decision that the
    # language is wrong uses text: the town labels of the configured language.
    def EnsureGameLanguage(scn):
        """Called on town screens. Switches the game language when it is wrong. Returns True if it was switched."""
        # Normally the first check decides; the others cover a switch that was aborted or a login still in progress.
        if runtimeContext._LANGUAGE_CHECKS_LEFT <= 0:
            return False
        runtimeContext._LANGUAGE_CHECKS_LEFT -= 1
        try:
            # Second best of three: 0.95 or more in the right language, 0.75 or less in a wrong one, so one label that
            # looks alike in another language (EdgeOfTown scores 0.81 in Traditional Chinese) cannot decide it.
            if sorted(CheckHow(scn, label) for label in ["Inn", "guild", "EdgeOfTown"])[-2] >= 0.85:
                return False
        except FileNotFoundError:
            return False # No labels for this language, nothing to compare with.
        # The labels were cut from the capital. Another town lays them out differently, so a miss alone does not
        # mean the language is wrong: switch only when the labels of some other language are seen on this screen.
        def labelsSeen(language):
            scores = []
            for label in ["Inn", "guild", "EdgeOfTown"]:
                path = FindFileCaseInsensitive(ResourcePath(os.path.join(IMAGE_FOLDER, language)), label + ".png")
                image = LoadImage(path) if path else None
                if image is None:
                    return 0
                scores.append(_check(scn, image)[1])
            return sorted(scores)[-2]
        if max(labelsSeen(other) for other in ["en_US", "zh_CN", "zh_TW"] if other != LANGUAGE_GAME) < 0.85:
            logger.debug(_("城镇标签在任何语言下都没有认出来(可能不是王都), 不切换游戏语言."))
            return False
        optionPos = {"en_US": [305, 827], "zh_CN": [313, 893], "zh_TW": [313, 960]}.get(LANGUAGE_GAME)
        if optionPos is None:
            logger.error(_("不支持自动切换到游戏语言{a}.".format(a=LANGUAGE_GAME)))
            return False
        logger.info(_("游戏语言与设置({a})不一致, 自动切换游戏语言.".format(a=LANGUAGE_GAME)))

        def step(pos, wait):
            # Every tap has to change the screen, otherwise stop before the next tap lands on something else.
            small = lambda: cv2.resize(cv2.cvtColor(ScreenShot(), cv2.COLOR_BGR2GRAY), (90, 160)).astype(float)
            before = small()
            Press(pos)
            Sleep(wait)
            return float(np.abs(small() - before).mean()) > 2

        if pos := CheckIf(scn, "PartyPanelToggle_collapsed"): # The panel stays open, so only open it when it is shut.
            step(pos, 2)
        for number, (pos, wait) in enumerate([([553, 1170], 3), ([622, 408], 3), ([636, 683], 2),
                                              (optionPos, 2), ([607, 1060], 3), ([607, 945], 5)], 1):
            if not step(pos, wait):
                logger.error(_("切换游戏语言在第{a}步没有看到画面变化, 放弃.".format(a=number)))
                for underscore in range(3):
                    PressReturn()
                    Sleep(1)
                return False
        # The game logs out, which resets what a restart resets.
        runtimeContext._COMBATSPD = False
        runtimeContext._ZOOMWORLDMAP = False
        return True
    def IdentifyState():
        nonlocal setting # 修改因果
        nonlocal runtimeContext # 特殊事件
        counter = 0
        while 1:
            screen = ScreenShot()
            logger.info(_("状态检查中...(第{a}次)".format(a=counter+1)))

            if GlobalStopEvent.is_set():
                raise StopRequested()

            if TryPressRetry(screen):
                    Sleep(2)

            if Press(CheckIf(screen,"startdownload",[[222,901,465,84]])):
                logger.info(_("确认, 下载, 确认."))
                Sleep(2)

            # intoWorldMap is the round map button of the town, the same in every language.
            if CheckIf(screen, "intoWorldMap", [[700,1420,200,180]]) and EnsureGameLanguage(screen):
                return IdentifyState()

            identifyConfig = [
                ("dungFlag",      DungeonState.Dungeon),
                ("chestFlag",     DungeonState.Chest),
                ("whowillopenit", DungeonState.Chest),
                ("mapFlag",       DungeonState.Map),
                ]
            for pattern, state in identifyConfig:
                if CheckIf(screen, pattern):
                    return State.Dungeon, state, screen
                
            if StateCombatCheck(screen):
                return State.Dungeon, DungeonState.Combat, screen

            screen = ScreenShot()

            if CheckIf(screen,"someonedead"):
                runtimeContext.record_special_event(_("复活队友"))
                ReloadStrategy()
                Sleep(1)
                for underscore in range(5):
                    Press([400+random.randint(0,100),750+random.randint(0,100)])
                    Sleep(1)

            if runtimeContext._TRAVEL and CheckIf(screen, "returnText"):
                # The Harken menu is open. Press the Travel button at its fixed position instead of Return.
                logger.info(_("在哈肯选择传送: {a}".format(a=runtimeContext._TRAVEL)))
                Press(runtimeContext._TRAVEL)
                runtimeContext._TRAVEL = None
                runtimeContext._TRAVEL_DONE = True
                runtimeContext._RESUMEAVAILABLE = False # resume would point at the old floor.
                Sleep(2)
                return IdentifyState()

            if Press(CheckIf(screen, "returnText")):
                Sleep(2)
                return IdentifyState()

            if CheckIf(screen,"returntoTown") or CheckIf(screen,"returntoTown_DH"):
                if (
                        (
                            setting.ACTIVE_REST and                         # 激活休息
                            runtimeContext._MEET_CHEST_OR_COMBAT and        # 遇到宝箱或战斗
                            RestIntervalReached()  # 每隔 REST_INTERVEL 次触发
                        )
                        or ShouldReassembleParty()                          # 定时重置队伍
                        or ShouldGetDailySupply()                           # 每日补给
                        or ShouldEmulatorRestart()                          # 定时重启模拟器
                    ):
                    FindCoordsOrElseExecuteFallbackAndWait("Inn",["return",[1,1]],1)
                    return State.Inn,DungeonState.Quit, screen
                else:
                    
                    logger.info(_("不满足回城条件, 跳过回城."))
                    return State.EoT,DungeonState.Quit,screen

            if CheckIf(screen, "worldmapflag"):
                if not runtimeContext._ZOOMWORLDMAP:
                    for underscore in range(3):
                        Press([100,1500])
                        Sleep(0.5)
                    Press([250,1500])
                    runtimeContext._ZOOMWORLDMAP = True
                # 定位流程包含了返回键, 有时会退出到大地图; 是否回城遵循与openworldmap相同的回城条件判断,
                # 避免像SSC/SSC_quit这种退出后直接落在大地图的任务, 每次都强制回城而忽略REST_INTERVEL设置.
                if quest._RTT:
                    if (
                            (
                                setting.ACTIVE_REST
                                and runtimeContext._MEET_CHEST_OR_COMBAT
                                and RestIntervalReached()
                            )
                            or ShouldReassembleParty()
                            or ShouldEmulatorRestart()
                            or quest._RTT_ALWAYS
                        ):
                        TeleportFromDungeonToCity(*quest._RTT)
                        return IdentifyState()
                    else:
                        logger.info(_("不满足回城条件, 跳过回城."))
                        return State.EoT,DungeonState.Quit,screen

            if pos:=(CheckIf(screen,"openworldmap")):
                if (
                        (
                            setting.ACTIVE_REST
                            and runtimeContext._MEET_CHEST_OR_COMBAT
                            and RestIntervalReached()
                        )
                        or ShouldReassembleParty()
                        or ShouldGetDailySupply()
                        or ShouldEmulatorRestart()
                    ):
                    Press(pos)
                    if quest._RTT:
                        TeleportFromDungeonToCity(*quest._RTT)
                    return IdentifyState()
                else:
                    logger.info(_("不满足回城条件, 跳过回城."))
                    return State.EoT,DungeonState.Quit,screen

            cities = ["City_RoyalCityLuknalia","City_fortress", "City_DHI","City_portTownGrandLegion"]
            if CheckIf(screen, "worldmapflag") and not any(CheckIf(screen, city) for city in cities):
                # The world map is open but shows no town (it stays where the last search left it, e.g. on a cave).
                # Bring the capital on screen first, otherwise the loop below never finds a town to go back to.
                SwipeWorldMapUntilVisible(cities[0], None, [550,1])
                screen = ScreenShot()
            for city in cities:
                if CheckIf(screen,city):
                    FindCoordsOrElseExecuteFallbackAndWait(["Inn","dungFlag"],[city,[1,1]],1)
                    if CheckIf(scn:=ScreenShot(),"Inn"):
                        return State.Inn,DungeonState.Quit, screen
                    elif CheckIf(scn,"dungFlag",[[833-50, 287-50,100,100]]):
                        return State.Dungeon,None, screen

            if (CheckIf(screen,"Inn")):
                return State.Inn, None, screen

            if quest._SPECIALFORCESTOPINGSYMBOL != None:
                for symbol in quest._SPECIALFORCESTOPINGSYMBOL:
                        if CheckIf(screen,symbol):
                            return State.Quit,DungeonState.Quit,screen
                        
            if quest._SPECIALDIALOGOPTION != None:
                for option in quest._SPECIALDIALOGOPTION:
                    if Press(CheckIf(screen,option)):
                        Press(CheckIf(screen,"bondmate_close",[[277,751,330,600]]))
                        if quest._SPECIALDIALOGOPTION_CALLBACK != None:
                            logger.info("由于触发了特殊对话, 使用了回调函数.")
                            quest._SPECIALDIALOGOPTION_CALLBACK(option)
                        return IdentifyState()

            if counter>=4:
                logger.info(_("看起来遇到了一些不太寻常的情况..."))
                if Press(CheckIf(screen,"RiseAgain")):
                    RiseAgainReset(reason = "combat")
                    return IdentifyState()
                if Press(CheckIf(screen, "sandman_recover")):
                    return IdentifyState()
                if Press(CheckIf(screen, "noProblem")):
                    return IdentifyState()
                if (CheckIf(screen,"accept_death_cursedWheel_timeLeap",[[334, 1372, 231, 78]])):
                    if (setting.ACTIVE_DIGGING):
                        ChangeQuest("FFXI-Org")
                    elif (setting.ACTIVE_BEG_MONEY):
                        ChangeQuest("7000G")
                    elif (setting.ACTIVE_FISHING):
                        ChangeQuest("fishing")
                    else:
                        logger.info(_("看起来你没有选择任何0火的替代选项. 那么就等两个小时吧."), summary=True)
                        Sleep(7300)
                        restartGame()
                if CheckIf(screen,"ambush") or CheckIf(screen,"ignore"):
                    SaveImage(screen)
                    if not (CheckIf(screen,"ambush") and CheckIf(screen,"ignore")):
                        logger.error(_("错误. 无法进行善恶切换. 只能匹配善恶选项其中之一. 请确保画质设置为\"中\"(速度优先)."))
                        SaveImage(screen,prefix="善恶")
                        raise TaskAborted
                    # KARMA_ADJUST_REMAINING 是仍需调整的善恶点数:
                    #   正数 -> 选"无视" (+1), 负数 -> 选"伏击" (-2).
                    #   到 0 即维持现状; 维持时若为 0, 先伏击(-2)并记 +2,
                    #   之后用无视(+1)逐步回到 0.
                    # KARMA_MAINTAIN 只用于界面显示: 用户选择非"维持"时为 False,
                    # 剩余点数归零后恢复为 True; 维持循环中的 +1/+2 不会改变它.
                    # 运行时只使用启动时的快照; 界面上的修改重启后才生效,
                    # 因此这里不再读取 config.json.
                    karma_adjust_remaining = int(str(setting.KARMA_ADJUST_REMAINING or "").strip() or 0)
                    karma_maintain = bool(setting.KARMA_MAINTAIN)

                    # 当剩余调整值变为0时, 调整结束
                    if karma_adjust_remaining == 0:
                        karma_maintain = True

                    # 开始维持
                    if karma_adjust_remaining == 0:
                        # 选择伏击, 该改动会造成善恶-2, 因此需要在未来+2
                        Press(CheckIf(screen,"ambush"))
                        new_str = "+2"
                    elif karma_adjust_remaining < 0:
                        Press(CheckIf(screen,"ambush"))
                        num = karma_adjust_remaining + 2
                        new_str = f"+{num}" if num >= 0 else str(num)
                    else:
                        Press(CheckIf(screen,"ignore"))
                        new_str = f"+{karma_adjust_remaining - 1}"

                    logger.info(_("已经进行善恶值调整. {a} 剩余尚未进行的善恶变化: {b}").format(
                        a=_("当前状态: 维持.") if karma_maintain else "",
                        b= new_str))
                    runtimeContext.record_special_event(_("善恶变化"))
                    setting.KARMA_ADJUST_REMAINING = new_str
                    setting.KARMA_MAINTAIN = karma_maintain
                    # 立即写入 config.json; 不通知 UI, 停止脚本后再按配置刷新界面.
                    SetVarsInGeneralConfig({
                        "KARMA_ADJUST_REMAINING": setting.KARMA_ADJUST_REMAINING,
                        "KARMA_MAINTAIN": setting.KARMA_MAINTAIN,
                    })
                    Sleep(2)

                for op in DIALOG_OPTION_IMAGE_LIST:
                    if Press(CheckIf(screen, "dialogueChoices/"+op)):
                        Sleep(2)
                        if op == "adventurersbones":
                            runtimeContext.record_special_event(_("购买了骨头"))
                        if op == "halfBone":
                            runtimeContext.record_special_event(_("购买了尸油"))
                        return IdentifyState()
                    
                if pos_b:=CheckIf(screen,"blessing"):
                    if pos:=CheckIf(screen, "combatClose"): # 如果因为某些原因点到了切换哈肯祝福, 进入了二次确认界面
                        Press(pos) # 我们把二次确认的界面关了, 无事发生
                    else:
                        Press(pos_b)
                
                if (CheckIf(screen,"multipeopledead")):
                    runtimeContext._SUICIDE = True # 准备尝试自杀
                    logger.info(_("死了好几个, 惨哦"))
                    # logger.info("Corpses strew the screen")
                    Press(CheckIf(screen,"skull"))
                    Sleep(2)

                PressReturn()
                Sleep(0.5)
                PressReturn()
            if counter>= setting.MAX_TRY_LIMIT:
                logger.info(_("看起来遇到了一些非同寻常的情况...重启游戏."))
                restartGame()
                counter = 0
            if counter>=4:
                Press([1,1])
                Sleep(0.25)
                Press([1,1])
                Sleep(0.25)
                Press([1,1])

            Sleep(1)
            counter += 1
        return None, None, screen
    def GameFrozenCheck(queue, scn,  tick= 10, threshold = 0.15):
        LENGTH = tick
        if scn is None:
            raise ValueError(_("GameFrozenCheck被传入了一个空值."))

        while len(queue) >= LENGTH:
            queue.pop(0)
        queue.append(scn)

        if not hasattr(GameFrozenCheck, "call_counter"):
            GameFrozenCheck.call_counter = 0
        GameFrozenCheck.call_counter += 1

        logger.debug(_("卡死检测截图 counter={a} length={b}".format(a=GameFrozenCheck.call_counter, b=len(queue))))

        if (GameFrozenCheck.call_counter % tick == 0) and (len(queue)==LENGTH):
            totalDiff = 0
            t = time.time()
            for i in range(1,LENGTH):
                grayThis = cv2.cvtColor(queue[i], cv2.COLOR_BGR2GRAY)
                grayLast = cv2.cvtColor(queue[i-1], cv2.COLOR_BGR2GRAY)
                mean_diff = cv2.absdiff(grayThis, grayLast).mean()/255
                totalDiff += mean_diff
            logger.info(f"卡死检测耗时: {time.time()-t:.5f}秒")
            logger.info(f"卡死检测结果: {totalDiff:.5f}")
            if totalDiff<=threshold:
                return queue, True
        return queue, False
    def StateCombatCheck(screen):
        combatActiveFlag = [
            "combatActive",
            "combatActive_2",
            "combatActive_3",
            "combatActive_4",
            ]
        for combat in combatActiveFlag:
            if pos:=CheckIf(screen,combat, [[0,0,150,80]]):
                return pos
        return None
    ##################################################################
    # 队伍站位调动模块.
    # 队伍状态卡片面板左下角箭头用于展开/收起; 面板右下角"人+循环箭头"图标用于
    # 进出站位编辑模式, 编辑模式下对两张角色卡片做拖动(swipe)即可交换站位.
    # 地下城里卡片面板默认是展开的, 不需要调用OpenPartyPanel(); 王城里默认是收起的,
    # 需要先调用OpenPartyPanel(). 面板展开/收起箭头在王城与地下城的画面位置不一样
    # (地下城压根没有这个按钮, 本来就展开), 展开/收起两种状态图标的位置也不一样,
    # 所以不能写死坐标, 要用模板匹配动态定位.
    PARTY_REORDER_TOGGLE = [770, 1180]
    PARTY_SLOT_COORDS = {
        "左上": (165, 1285), "中上": (465, 1285), "右上": (765, 1285),
        "左下": (165, 1465), "中下": (465, 1465), "右下": (765, 1465),
    }
    def OpenPartyPanel():
        """展开队伍状态卡片面板(王城默认收起; 地下城通常已是展开状态, 不需要调用).
        用模板匹配动态找"展开"箭头的位置再点, 返回是否成功(找不到说明可能已经是展开状态)."""
        pos = CheckIf(ScreenShot(), "PartyPanelToggle_collapsed")
        if not pos:
            return False
        Press(pos)
        Sleep(1)
        return True
    def ClosePartyPanel():
        """收起队伍状态卡片面板(王城用; 地下城默认展开, 一般不需要调用).
        用模板匹配动态找"收起"箭头的位置再点, 返回是否成功(找不到说明可能已经是收起状态)."""
        pos = CheckIf(ScreenShot(), "PartyPanelToggle_expanded")
        if not pos:
            return False
        Press(pos)
        Sleep(1)
        return True
    def TogglePartyReorderMode():
        """进出站位编辑模式. 调用前面板必须已经展开(地下城默认展开, 王城先调用OpenPartyPanel())."""
        Press(PARTY_REORDER_TOGGLE)
        Sleep(1.5)
    # The "name strip" of every slot (the thin strip of a card that holds the character name) is what tells who stands
    # there. No OCR: the white name text is cut out of the strip and compared as an image, like everywhere else here.
    PARTY_SLOT_NAME_ROI = {
        "左上": (20, 1277, 260, 25), "中上": (320, 1277, 260, 25), "右上": (620, 1277, 260, 25),
        "左下": (20, 1457, 260, 25), "中下": (320, 1457, 260, 25), "右下": (620, 1457, 260, 25),
    }
    PARTY_NAME_TEXT_MIN_BRIGHTNESS = 200 # The name is white; the translucent card and the scene behind it are darker.
    def PartyNameMask(strip):
        """Keep only the white name text of a name strip, so the scene behind the translucent card does not matter."""
        gray = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
        return (gray > PARTY_NAME_TEXT_MIN_BRIGHTNESS).astype(np.uint8) * 255
    def SwapPartySlots(slot_a, slot_b, max_attempts=4):
        """交换两个站位上的角色, 自带进出编辑模式+失败重试(实测拖动偶尔不生效,
        单次操作不可靠, 必须验证真的变了才能算数).
        slot_a/slot_b 取值: "左上"/"中上"/"右上"/"左下"/"中下"/"右下".
        面板必须已经展开(地下城默认展开; 王城先调用OpenPartyPanel()). 返回是否成功."""
        x, y, w, h = PARTY_SLOT_NAME_ROI[slot_a]
        before = ScreenShot()[y:y+h, x:x+w]
        pos_a = PARTY_SLOT_COORDS[slot_a]
        pos_b = PARTY_SLOT_COORDS[slot_b]
        for attempt in range(1, max_attempts+1):
            TogglePartyReorderMode()
            DeviceShell(f"input swipe {pos_a[0]} {pos_a[1]} {pos_b[0]} {pos_b[1]} 800")
            Sleep(1.5)
            TogglePartyReorderMode()
            after = ScreenShot()[y:y+h, x:x+w]
            if cv2.matchTemplate(after, before, cv2.TM_CCOEFF_NORMED).max() < 0.9:
                return True
            logger.debug(f"站位交换{slot_a}<->{slot_b}第{attempt}次尝试似乎没生效, 重试.")
        logger.error(_("站位交换{a}<->{b}重试{c}次后仍未生效.").format(a=slot_a, b=slot_b, c=max_attempts))
        return False
    def CapturePartySlotFingerprints():
        """Cut the white name text out of the name strip of each of the six party cards, as a fingerprint of who stands
        in that slot. Only the name strip (PARTY_SLOT_NAME_ROI) is used; HP/MP/SP are never read.
        The party panel must already be expanded (the six cards visible); edit mode is not needed."""
        scn = ScreenShot()
        return {slot: PartyNameMask(scn[y:y+h, x:x+w]) for slot, (x, y, w, h) in PARTY_SLOT_NAME_ROI.items()}
    def RecordInitialPartyPositions():
        """任务开始时记录一次初始站位基准, 存进runtimeContext._PARTY_POSITION_BASELINE,
        之后战斗/开箱后用RestorePartyPositions()比对复原. 如果当前不在王城, 先想办法回城
        (复用leaveDung/returntotown等现有回城手段), 回城后再展开面板记录."""
        if not CheckIf(ScreenShot(), "Inn"):
            FindCoordsOrElseExecuteFallbackAndWait(
                "Inn", ["returntotown", "returnText", "leaveDung", "return", [1, 1]], 2)
        OpenPartyPanel()
        baseline = CapturePartySlotFingerprints()
        ClosePartyPanel()
        runtimeContext._PARTY_POSITION_BASELINE = baseline
        logger.info(_("已记录初始队伍站位."))
        return baseline
    def RestorePartyPositions():
        """检查当前站位是否与runtimeContext._PARTY_POSITION_BASELINE(由RecordInitialPartyPositions()记录的
        "正确站位"快照)一致, 不一致就自动交换复原. 返回是否做了复原.
        没有记录基准站位(面板没有勾选此选项, 或还没记录)时什么都不做.
        只能在面板已展开的画面调用(地下城默认展开; 王城需要先OpenPartyPanel())."""
        if runtimeContext._PARTY_POSITION_BASELINE is None:
            return False
        scn = ScreenShot()
        # current_slot -> (该站位此刻的人在baseline里原本站哪, 匹配度)
        current_to_baseline = {}
        for cur_slot, (x, y, w, h) in PARTY_SLOT_NAME_ROI.items():
            crop = PartyNameMask(scn[y:y+h, x:x+w])
            best_slot, best_val = None, -1
            for base_slot, fingerprint in runtimeContext._PARTY_POSITION_BASELINE.items():
                val = cv2.matchTemplate(crop, fingerprint, cv2.TM_CCOEFF_NORMED).max()
                if val > best_val:
                    best_slot, best_val = base_slot, val
            current_to_baseline[cur_slot] = (best_slot, best_val)

        # Every character must be found exactly once; otherwise the cards are not (all) on screen and nothing is done.
        if {base for base, val in current_to_baseline.values()} != set(PARTY_SLOT_NAME_ROI):
            logger.info(_("队伍卡片无法确认, 本次不复原站位."))
            return False
        if all(base == cur for cur, (base, val) in current_to_baseline.items()):
            return False

        logger.info(_("检测到队伍站位变动, 正在复原..."))
        for slot, (base_slot, val) in current_to_baseline.items():
            logger.debug(f"站位{slot}此刻是原本站{base_slot}的角色(匹配度{val:.2f}).")

        remaining = dict(current_to_baseline)
        for target_slot in PARTY_SLOT_NAME_ROI:
            # 找出原本该站target_slot的人, 现在实际站在哪个槽位.
            cur_holder = next(s for s, (base, val) in remaining.items() if base == target_slot)
            if cur_holder != target_slot:
                if SwapPartySlots(target_slot, cur_holder):
                    remaining[target_slot], remaining[cur_holder] = remaining[cur_holder], remaining[target_slot]
        return True
    def StateInn(force_rest=False):
        """force_rest: rest regardless of the interval and of whether a fight or chest happened (the panel switch still applies)."""
        if ShouldReassembleParty():
            ReassembleParty()
            interval = max(setting.RE_ASSEMBLE_PARTY_INTERVAL, 1)
            runtimeContext.REASSEMBLE_PARTY_PERIOD_INDEX = int(runtimeContext._TOTALTIME // (interval * 3600))
        if ShouldGetDailySupply():
            GetDailySupply()
        if setting.ACTIVE_DAILY_MISSION:
            GetDailyMissionReward()
        # The party is in town here, before the rest: after it the inn screen is still fading out when the town is checked.
        StateDispatchSafely()
        if not force_rest and not runtimeContext._MEET_CHEST_OR_COMBAT:
            logger.info(_("因为没有遇到战斗或宝箱, 跳过住宿."))
        elif not setting.ACTIVE_REST:
            logger.info(_("因为面板设置, 跳过住宿."))
        elif not force_rest and not RestIntervalReached():
            logger.info(_("还有许多地下城要刷. 面具男, 现在还不能休息哦."))
        else:
            logger.info(_("休息时间到!"))
            FindCoordsOrElseExecuteFallbackAndWait("Economy", ["Inn","Stay",[1,1]],2)
            if setting.ACTIVE_ROYALSUITE_REST and CheckIf(ScreenShot(),"royalsuite"):
                FindCoordsOrElseExecuteFallbackAndWait("OK",["Inn","Stay","royalsuite",[1,1]],2)
            else:
                FindCoordsOrElseExecuteFallbackAndWait("OK",["Inn","Stay","Economy",[1,1]],2)
            
            FindCoordsOrElseExecuteFallbackAndWait("Stay",["OK",[299,1464]],2)
            PressReturn()
            runtimeContext.NEED_RECOVER_WHEN_REST = True
    ##################################################################
    # Dispatch module.
    # Back in town, the Adventurer's Guild icon shows a blue dot when a dispatch has finished, but the same dot
    # also shows for other things (e.g. a completed bounty). So the guild is entered first and only the dot next to
    # the "Dispatch" entry decides whether anything is done. Every finished dispatch is sent out again with the same
    # members (the "Redispatch" button); changing the members is left to the player.
    # Screen positions below are for the 900x1600 screen the bot always runs at.
    DISPATCH_BLUE_MIN_PIXELS = 100 # A blue dot is about 340 pixels, 0 when absent.
    DISPATCH_MENU_BUTTON = [745, 358] # "Dispatch" entry of the guild menu.
    DISPATCH_MENU_DOT_ROI = [563, 331, 50, 50] # Where the blue dot next to that entry is.
    GUILD_MENU_EXIT = [745, 1000]
    DISPATCH_LIST_BACK = [150, 1525]
    def CountBlueDot(screenImage, roi):
        x, y, w, h = roi
        hsv = cv2.cvtColor(screenImage[max(y,0):y+h, max(x,0):x+w], cv2.COLOR_BGR2HSV)
        mask = (hsv[:,:,0] >= 95) & (hsv[:,:,0] <= 125) & (hsv[:,:,1] > 150) & (hsv[:,:,2] > 170)
        return int(mask.sum())
    def DispatchWaitFor(names, timeout, interval = 2):
        """Return (name, position) of the first template in names that is on screen, or (None, None) after timeout seconds."""
        startTime = time.time()
        while True:
            if GlobalStopEvent.is_set():
                raise StopRequested()
            scn = ScreenShot()
            for name in names:
                if pos := CheckIf(scn, name):
                    return name, pos
            if time.time() - startTime >= timeout:
                return None, None
            Sleep(interval)
    def DispatchBackToTown():
        """Leave the dispatch screens and the guild until the town is on screen again. Returns True when it is."""
        for underscore in range(8):
            scn = ScreenShot()
            if CheckIf(scn, "Inn"):
                return True
            if CheckIf(scn, "dispatch/RequestList"):
                Press(DISPATCH_LIST_BACK)
            elif CheckIf(scn, "guildRequest"):
                Press(GUILD_MENU_EXIT)
            else:
                PressReturn()
            Sleep(3)
        return False
    def StateDispatch():
        """Send every finished dispatch out again. Returns how many were sent."""
        scn = ScreenShot()
        guildPos = CheckIf(scn, "guild")
        if not guildPos:
            return 0
        # The dot on the town icon: 48 pixels right of and 99 pixels above the centre of the guild label.
        if CountBlueDot(scn, [guildPos[0]+48-30, guildPos[1]-99-30, 60, 60]) < DISPATCH_BLUE_MIN_PIXELS:
            return 0

        logger.info(_("冒险者公会有蓝点, 进入公会检查派遣."))
        Press([guildPos[0]-5, guildPos[1]-54]) # The guild icon, just above its label.
        name, underscore = DispatchWaitFor(["guildRequest"], 20)
        if name is None:
            logger.info(_("没有进入公会菜单, 放弃检查派遣."))
            DispatchBackToTown()
            return 0

        if CountBlueDot(ScreenShot(), DISPATCH_MENU_DOT_ROI) < DISPATCH_BLUE_MIN_PIXELS:
            logger.info(_("公会里派遣没有蓝点(蓝点来自别的事项), 不处理派遣."))
            DispatchBackToTown()
            return 0

        Press(DISPATCH_MENU_BUTTON)
        Sleep(3)
        sent = 0
        for underscore in range(10): # One report per round; ten is far more than there are dispatch slots.
            name, pos = DispatchWaitFor(["dispatch/Redispatch", "dispatch/RequestList"], 60)
            if name != "dispatch/Redispatch":
                break # The request list means every report has been dealt with; None means something is off.
            Sleep(3) # The report screen is still animating in when the button is first detected; a tap right away can be lost.
            Press(pos)
            sent += 1
            logger.info(_("重新派遣第{a}批.".format(a=sent)))
            runtimeContext.record_special_event(_("重新派遣"))
            # A message "... leave the Adventurer's Guild with the client." shows up a moment later and has to be
            # tapped away. Tapping the screen centre does nothing, tapping the corner does.
            DispatchWaitFor(["dispatch/LeaveMsg"], 20)
            Sleep(1)
            Press([1,1])
            # Wait until the old report is gone, otherwise it would be redispatched twice.
            for underscore2 in range(10):
                if not CheckIf(ScreenShot(), "dispatch/Redispatch"):
                    break
                Sleep(2)

        DispatchWaitFor(["dispatch/RequestList"], 30)
        if not DispatchBackToTown():
            logger.error(_("派遣处理完后没有回到城镇."))
        logger.info(_("派遣检查结束, 共重新派遣{a}批.".format(a=sent)))
        return sent
    def StateDispatchSafely():
        # Dispatch is a side task: a failure in it (e.g. templates missing for another game language)
        # must not stop the farm.
        try:
            StateDispatch()
        except (RestartSignal, StopRequested):
            raise
        except Exception as e:
            logger.error(f"Dispatch module failed, skipped: {e}")
    SHOP_MENU_EXIT = [745, 1000] # "Leave" entry of the shop menu.
    SHOP_MENU_BUY_ROI = [[700, 648, 80, 36]] # The "Buy" entry of the shop menu; the same word is also a button elsewhere.
    SHOP_LIST_BACK = [150, 1525]
    SHOP_LIST_SWIPE = "input swipe 240 900 240 300 400" # Drags the item list up by several entries.
    SHOP_LAST_ITEM = [240, 920] # The bottom entry of the list once it is scrolled to its end.
    SHOP_PLUS = [551, 1360]
    SHOP_BUY_BUTTON = [447, 1515]
    SHOP_BAIT_STACK = 50 # How many baits the bait box holds.
    def ShopBackToTown():
        """Leave the shop screens until the town is on screen again. Returns True when it is."""
        for underscore in range(8):
            scn = ScreenShot()
            if CheckIf(scn, "Inn"):
                return True
            if CheckIf(scn, "shop/ListTitle"):
                Press(SHOP_LIST_BACK)
            elif CheckIf(scn, "shop/MenuBuy", SHOP_MENU_BUY_ROI):
                Press(SHOP_MENU_EXIT)
            else:
                PressReturn()
            Sleep(3)
        return False
    def StateRestockBait():
        """In town: buy the most expensive bait of the item shop (the last entry of its list) and put it into the bait
        box. Returns True when the purchase went through."""
        scn = ScreenShot()
        shopPos = CheckIf(scn, "shop/ItemShop")
        if not shopPos:
            logger.info("Restock bait: no item shop found in town.")
            return False
        logger.info("Restock bait: going to the item shop.")
        Press([shopPos[0], shopPos[1]-54]) # The shop icon, just above its label.
        name, pos = DispatchWaitFor(["shop/MenuBuy"], 20)
        if name is None:
            logger.info("Restock bait: the shop menu did not open, giving up.")
            ShopBackToTown()
            return False
        Press(pos)
        name, underscore = DispatchWaitFor(["shop/ListTitle"], 20)
        if name is None:
            logger.info("Restock bait: the buy screen did not open, giving up.")
            ShopBackToTown()
            return False
        Sleep(1)
        # The baits sit at the end of the list, sorted by price: scroll to the end and take the last entry.
        for underscore in range(6):
            DeviceShell(SHOP_LIST_SWIPE)
            Sleep(0.5)
        Sleep(1)
        Press(SHOP_LAST_ITEM)
        Sleep(1)
        for underscore in range(SHOP_BAIT_STACK - 1):
            Press(SHOP_PLUS)
        Sleep(1)
        Press(SHOP_BUY_BUTTON)
        name, pos = DispatchWaitFor(["shop/ToBaitBox"], 10)
        bought = name is not None
        if bought:
            Press(pos)
            Sleep(2)
            logger.info("Restock bait: bought and put into the bait box.")
            runtimeContext.record_special_event("Bait restocked")
        else:
            logger.info("Restock bait: no bait box option appeared, the purchase did not go through.")
        if not ShopBackToTown():
            logger.error("Restock bait: did not get back to town afterwards.")
        return bought
    # The two spots of the lake-south dungeon where worms can be dug: the map pixel after the top-right drag (like every
    # "position" target) and the heading the dig needs there. They are not tied to the yellow check marks, which
    # disappear once the user clears them.
    WORM_SPOTS = [
        (TargetInfo("position", "右上", [553, 875]), "S"),
        (TargetInfo("position", "右上", [607, 1034]), "N"),
    ]
    HEADINGS = "NESW" # Clockwise: a swipe to the right turns the party one step along this string.
    MAGNIFIER_BUTTON = [52, 1180]
    SEARCH_CLOSE_BUTTON = [825, 1530]
    LIGHT_SPOT_MIN_PIXELS = 60 # Near-white pixels under the toolbar when a light spot is on the floor (155-276 seen, 7-12 without).
    def PlayerHeading(scn):
        """The heading ("N", "E", "S" or "W") of the yellow arrow on the minimap, None when it is not visible."""
        hsv = cv2.cvtColor(CutRoI(scn, [[735, 105, 55, 65]]), cv2.COLOR_BGR2HSV)
        mask = (hsv[:,:,0] >= 20) & (hsv[:,:,0] <= 35) & (hsv[:,:,1] > 150) & (hsv[:,:,2] > 200)
        ys, xs = np.nonzero(mask)
        if len(xs) < 15:
            return None
        # The tip of the arrow lies farther from the centre of its pixels than the base does.
        reach = {"N": ys.mean() - ys.min(), "S": ys.max() - ys.mean(), "W": xs.mean() - xs.min(), "E": xs.max() - xs.mean()}
        return max(reach, key=reach.get)
    def TurnTo(heading):
        for underscore in range(4):
            current = PlayerHeading(ScreenShot())
            if current is None or current == heading:
                return current == heading
            steps = (HEADINGS.index(heading) - HEADINGS.index(current)) % 4
            if steps == 3:
                DeviceShell("input swipe 600 500 200 500 300") # One step anticlockwise.
            else:
                DeviceShell("input swipe 200 500 600 500 300") # One step clockwise; two steps are two swipes.
            Sleep(2.5)
        return False
    def LightSpotPixels(scn):
        return int((CutRoI(scn, [[300, 1130, 300, 170]]).min(axis=2) > 235).sum())
    def DigWormsAt(index, continuing = False):
        """Walk to a worm spot, face the dig direction and dig when a light spot is on the floor. continuing: the party is
        already inside the dungeon. Returns True when something was dug."""
        spot, facing = WORM_SPOTS[index]
        RestartableSequenceExecution(
            lambda: StateDungeon([spot], continuing=continuing)
            )
        # StateDungeon may leave the map open once the spot is reached; close it to see the minimap and the floor.
        # Only press Back when the map is really open: tapping the party panel instead opens a character page.
        if CheckIf(ScreenShot(), "mapFlag"):
            PressReturn()
            Sleep(2)
        if not TurnTo(facing):
            logger.info(f"Worm spot {index}: could not face {facing}.")
            return False
        scn = ScreenShot()
        lightPixels = LightSpotPixels(scn)
        if lightPixels < LIGHT_SPOT_MIN_PIXELS:
            logger.info(f"Worm spot {index}: no light spot ({lightPixels} bright pixels), nothing to dig.")
            SaveImage(scn, prefix="worm_nolight")
            return False
        Press(MAGNIFIER_BUTTON)
        Sleep(2.5)
        # In the search view the light spot is a large white blob, centred on the spot.
        mask = CutRoI(ScreenShot(), [[200, 1000, 500, 500]]).min(axis=2) > 235
        ys, xs = np.nonzero(mask)
        if len(xs) == 0:
            logger.info(f"Worm spot {index}: no light spot in the search view, closing it.")
            Press(SEARCH_CLOSE_BUTTON)
            Sleep(2)
            return False
        Press([int(xs.mean()) + 200, int(ys.mean()) + 1000])
        logger.info(f"Worm spot {index}: digging.")
        # The dig plays a few dialogue pages ("dug up the ground", the worm, how many); tap them away.
        for underscore in range(10):
            Sleep(3)
            if CheckIf(ScreenShot(), "dungFlag"):
                break
            Press([450, 700])
        runtimeContext.record_special_event("Worms dug")
        return True
    def StateEoT():
        runtimeContext._RESUMEAVAILABLE = False

        def mainEoT():
            if not quest._EOT:
                return

            acts = {e[0]: e for e in quest._EOT}

            while True:
                if GlobalStopEvent.is_set():
                    raise StopRequested()
                # 先把画面推进到至少包含一个可用于定位的 flag.
                # 找不到时由该函数自己按 fallback 重试, 超过上限会重启游戏.
                FindCoordsOrElseExecuteFallbackAndWait(
                    ["dungFlag", "EoTreturn", "worldmapflag", "openworldmap",
                     "returntotown", "returntotown_DH", "Inn", "EdgeOfTown", "intoWorldMap"],
                    [[1, 1],[1, 1]],
                    2,
                )
                scn = ScreenShot()

                # 终点
                if CheckIf(scn, "dungFlag"):
                    logger.info(_("进入地下城"))
                    return

                # 定位
                if CheckIf(scn, "openworldmap") or CheckIf(scn, "returntotown") or CheckIf(scn, "returntotown_DH"):
                    level = "L1"
                elif CheckIf(scn, "EoTreturn"):
                    level = "L2"
                elif CheckIf(scn, "worldmapflag"):
                    level = "worldmap"
                elif CheckIf(scn, "Inn") or CheckIf(scn, "EdgeOfTown") or CheckIf(scn, "intoWorldMap"):
                    level = "town"
                else:
                    continue

                logger.info(_("当前层级: {a}".format(a=level)))

                entry = acts.get(level)

                # 行动: 层级决定操作
                if entry:
                    if level == "town":
                        if entry[1] == "world":
                            Press(FindCoordsOrElseExecuteFallbackAndWait(
                                "intoWorldMap",
                                ["closePartyInfo",
                                    "closePartyInfo_waterway",
                                    "closePartyInfo_fortress",
                                    [550, 1],[550, 1],],
                                1))
                            Sleep(2)
                        elif entry[1] == "EOT":
                            Press(FindCoordsOrElseExecuteFallbackAndWait(
                                "EdgeOfTown", [[550, 1],[550, 1]], 1))
                            Sleep(2)
                    elif level == "worldmap":
                        TeleportFromCityToWorldLocation(
                            entry[1],
                            entry[2] if len(entry) > 2 else [1, 1],
                            entry[3] if len(entry) > 3 else [550, 1],
                        )
                        Sleep(1)

                    elif level in ("L1", "L2"):
                        FindCoordsOrElseExecuteFallbackAndWait(
                            [entry[1],"dungFlag"],
                            entry[2] if len(entry) > 2 else [1, 1],
                            1,
                        )
                        Press(CheckIf(ScreenShot(), entry[1]))
                        Sleep(1)

                # 等待动画结束
                Sleep(1)                

        RestartableSequenceExecution(
            lambda: mainEoT()
            )
        return
    def StateCombat():
        if runtimeContext._TIME_COMBAT==0:
            runtimeContext._TIME_COMBAT = time.time()
        
        def AutoThisChar():
            Press([850,1090])
            Sleep(0.5)
            Press([850,1090])
            Sleep(2)
            return
        def ActiveAutoCombat():
            scn = ScreenShot()

            roi = CutRoI(scn, [[842, 1124 - 42, 35, 13]])

            # 分别计算与两张模板的匹配度
            score_enable = CheckHow(roi, "spellskill/CombatAutoEnable")
            score_disable   = CheckHow(roi, "spellskill/CombatAutoDisable")

            logger.debug(f"自动战斗图标匹配: enable={score_enable:.4f}, disable={score_disable:.4f}")

            # 谁高就是谁
            if score_enable > score_disable:
                # 黄色图 —— 假设为自动战斗已开启
                logger.debug("自动战斗已开启（黄色图标）")
            else:
                # 灰白图 —— 自动战斗禁用，点击开启
                logger.debug("自动战斗未开启（灰白图标），点击开启")
                Press([850, 1090])

            Sleep(5)
            return
        def SkillLvlSelectAndDoubleCheck(skillPos,skilllvl, supportTarget):
            skillPosDict = {"左上技能":[266,965],"右上技能":[640,965],"左下技能":[266,1054],"右下技能":[640,1054]}
            supportTargetDict = {"左上角色": [200,1200], "中上角色": [450,1200], "右上角色": [700,1200], "左下角色":[200,1400], "中下角色":[450,1400], "右下角色":[700,1400]}

            # 打开详情界面
            skillPosCoord = skillPosDict.get(skillPos)
            if skillPosCoord is None:
                logger.error(_("未知的技能位置: {a}, 使用自动战斗.").format(a=skillPos))
                AutoThisChar()
                return
            into_detail = False
            for underscore in range(3):
                Press(skillPosCoord)
                Sleep(1)
                if CheckIf(ScreenShot(),"spellskill/skillDetail"):
                    into_detail = True
                    break
            if not into_detail:
                logger.info(_("没有检测到任务详情界面. 疑似法力不足, 使用自动战斗."))
                for underscore in range(3):
                    PressReturn()
                    Sleep(0.2)

                AutoThisChar()
                return

            # 设置等级
            Sleep(1)
            scn = ScreenShot()
            has_lv_1 = (CheckIf(scn,rf"spellskill\skillLvl\lv1")) or (CheckIf(scn,rf"spellskill\skillLvl\s_lv1"))
            if (not has_lv_1):
                if (skilllvl>=2):
                    logger.error(_("错误: 设定了高于1级的技能, 但并未检测到技能等级.\n 使用默认技能."))
            else:
                if skilllvl!=1:
                    has_lv_x = (CheckIf(scn,rf"spellskill\skillLvl\lv{skilllvl}")) or (CheckIf(scn,rf"spellskill\skillLvl\s_lv{skilllvl}"))
                else:
                    has_lv_x = has_lv_1

                if not has_lv_x:
                    skilllvl = 1
                    logger.error(_("错误: 未检测到目标等级\n 使用1级技能."))
                if not Press(CheckIf(scn,rf"spellskill\skillLvl\lv{skilllvl}")):
                    if not Press(CheckIf(scn,rf"spellskill\skillLvl\s_lv{skilllvl}")):
                        logger.error(_("错误: 我认为不可能发生这种情况. 请务必告诉我."))

            # 辅助技能
            if CheckIf(ScreenShot(),"supportSkillCheck",[[677,1475,189,80]]):
                if supportTarget in supportTargetDict.keys():
                    Press(supportTargetDict[supportTarget])
                    logger.info(_("释放了位于\"{a}\"的辅助技能, 技能等级为{b}, 释放对象为{c}".format(a=skillPos, b=skilllvl, c=supportTarget)))

            # 确认
            scn = ScreenShot()
            if Press(CheckIf(scn,"OK")):
                logger.info(_("释放了位于\"{a}\"的全体技能, 技能等级为{b}.".format(a=skillPos, b=skilllvl)))
                Sleep(2)
            else:
                candidates,result_image = StateCombat_DetectArrow(CutRoI(scn,[[0,61,900,863]]))
                
                if candidates is not None:
                    # SaveImage(result_image)
                    for index, (x, y, score, label) in enumerate(candidates):
                        if index >= 3: # 只点前三
                            break
                        for i in range(5):
                            Press([x,y+161+i*15]) # +161因为CutRoI.
                            Sleep(0.05)
                        logger.info(f"点击箭头 #{index+1}: 位于({x},{y}), 总分{score:.3f}, 通道{label}.")
                else:
                    x0, y0 = 0, 560
                    cols = 8
                    rows = 3
                    cell_w = 110
                    cell_h = 110

                    for row in range(rows):
                        for col in range(cols):
                            left = x0 + col * cell_w
                            top = y0 + row * cell_h
                            x = left + random.random() * cell_w
                            y = top + random.random() * cell_h
                            Press([x, y])
                            Sleep(0.05)

                    logger.info(_("释放了位于\"{a}\"的单体技能, 技能等级为{b}. 随机选择敌方目标.".format(a=skillPos, b=skilllvl)))
                Sleep(2)

            # 资源不足
            Sleep(1)
            scn = ScreenShot()
            if CheckIf(scn,"notenoughsp") or CheckIf(scn,"notenoughmp"):
                for underscore in range(3):
                    PressReturn()
                    Sleep(0.2)

                SkillLvlSelectAndDoubleCheck(skillPos,1,supportTarget)
                return

        ###################################################################################
        # 主逻辑开始
        # 0. 开启二倍速
        screen = ScreenShot()
        if Press(CheckIf(screen,"combatSpd")) or Press(CheckIf(screen,"combatSpd_DHI")):
            runtimeContext._COMBATSPD = True
            Sleep(1)
  
        # 1. 获取当前策略中的技能设置列表
        skill_settings = runtimeContext.CURRENT_STRATEGY.get("skill_settings", [])
        aac = False
        if runtimeContext.CURRENT_STRATEGY == {}:
            logger.error(_("错误: 当前战斗策略内容为空. 使用全自动战斗."))
            aac = True
        elif runtimeContext.CURRENT_STRATEGY.get("group_name","") == "全自动战斗":
            logger.info(_("当前战斗为\"全自动战斗\", 因此使用全自动战斗."))
            aac = True
        elif skill_settings == []:
            logger.info(_("当前战斗技能列表内容为空, 因此使用全自动战斗."))
            aac = True
        
        if aac:
            ActiveAutoCombat()
            return

        # 2. 非全自动模式：点击任意键直到出现“flee”图片
        [pos_x, pos_y] = FindCoordsOrElseExecuteFallbackAndWait(["flee","chestFlag","dungFlag", "someonedead","multipeopledead","RiseAgain"],[1,1],1)
        if (pos_x>=735)and(pos_x<=735+126)and(pos_y>=1158)and(pos_y<=1158+68):
            pass
        else:
            logger.debug(_("战斗已结束."))
            return

        # 3. 进行匹配
        highest_match_rate = 0
        target_skill = None
        scn = ScreenShot()
        t = time.time()
        for skill in skill_settings:
            role_var = skill.get("role_var")
            if not role_var:  # 如果 role_var 为空则跳过
                continue
            base_id = role_var if role_var in CHAR_LIST else CHAR_DISPLAY_TO_ID.get(role_var)
            if not base_id:
                continue
            for candidate in [base_id, base_id + "_sp", base_id + "_alt"]:
                # 构造图片完整路径并检查是否存在
                img_path = os.path.join(IMAGE_FOLDER, "common","spellskill", "char", f"{candidate}.png")
                full_path = ResourcePath(img_path)
                if os.path.exists(full_path):
                    match_rate = CheckHow(scn, f"spellskill/char/{candidate}", [[87,55,73,51]])
                    if match_rate > highest_match_rate:
                        highest_match_rate = match_rate
                        target_skill = skill
                        logger.debug(_("最佳 {a}, {b}".format(a=candidate, b=highest_match_rate)))
        logger.debug(f"匹配时间 {time.time() - t}")

        # 4. 判断匹配率是否达标
        if highest_match_rate < 0.80:
            logger.info(_("并未设定该角色的行为, 使用自动战斗."))
            AutoThisChar()
            return

        # 5. 按照技能等级释放技能
        if target_skill.get("skill_var") == "防御":
            Press([513,1200])
            Sleep(0.1)
            Press([513,1200])
            Sleep(0.1)
        else:
            SkillLvlSelectAndDoubleCheck(target_skill.get("skill_var"), target_skill.get("skill_lvl"), target_skill.get("target_var"))

        # 6. 释放技能后删除条目
        if target_skill in runtimeContext.CURRENT_STRATEGY.get("skill_settings", []):
            runtimeContext.CURRENT_STRATEGY["skill_settings"].remove(target_skill)
            logger.debug(_("技能已释放，已从当前策略队列中移除。"))

            if runtimeContext.CURRENT_STRATEGY.get("complete_one_as_all", False) == True:
                logger.info("由于面板设置, 在完成了任一技能后清空当前策略.")
                runtimeContext.CURRENT_STRATEGY["skill_settings"].clear()

        return
    def StateMap_FindSwipeClick(targetInfo : TargetInfo):
        ### return = None: 视为没找到, 大约等于目标点结束.
        ### return = [x,y]: 视为找到, [x,y]是坐标.
        target = targetInfo.target
        roi = targetInfo.roi
        for i in range(len(targetInfo.swipeDir)):
            scn = ScreenShot()
            if not CheckIf(scn,"mapFlag"):
                raise KeyError(_("地图不可用."))

            swipeDir = targetInfo.swipeDir[i]
            if swipeDir!=None:
                logger.debug(f"拖动地图:{swipeDir[0]} {swipeDir[1]} {swipeDir[2]} {swipeDir[3]}")
                DeviceShell(f"input swipe {swipeDir[0]} {swipeDir[1]} {swipeDir[2]} {swipeDir[3]}")
                Sleep(2)
                scn = ScreenShot()
            
            targetPos = None
            if target == "position":
                logger.info(_("当前目标: 地点{a}".format(a=roi)))
                targetPos = CheckIf_ReachPosition(scn,targetInfo)
            elif target in ['harken','Bharken']:
                targetPos = CheckIf_harkenStair(scn,targetInfo)
            elif os.path.basename(os.path.normpath(target)).startswith("stair"):
                logger.info(_("当前目标: 楼梯{a}".format(a=target)))
                targetPos = CheckIf_throughStair(scn,targetInfo)
            else:
                logger.info(_("搜索{a}...".format(a=target)))
                if targetPos:=CheckIf(scn,target,roi):
                    logger.info(_("找到了 {a}! {b}".format(a=target, b=targetPos)))
                    if (target == "chest") and (swipeDir!= None):
                        logger.debug(_("宝箱热力图: 地图:{a} 方向:{b} 位置:{c}".format(a=setting.FARM_TARGET, b=swipeDir, c=targetPos)))
                    Sleep(1)
                    break
            if targetPos!=None:
                return targetPos
        return targetPos
    def StateMoving_CheckStop(reason=None):
        runtimeContext._RESUMEAVAILABLE = True
        lastscreen = None
        dungState = None
        if reason:
            logger.info(_("面具男, 移动. (目标: {a})".format(a=reason)))
        else:
            logger.info(_("面具男, 移动."))
        while 1:
            Sleep(3)
            underscore, dungState,screen = IdentifyState()
            if dungState == DungeonState.Map:
                logger.info(_("开始移动失败. 不要停下来啊面具男!"))
                FindCoordsOrElseExecuteFallbackAndWait("dungFlag",[[280,1433],[1,1]],1)
                dungState = dungState.Dungeon
                break
            if dungState != DungeonState.Dungeon:
                logger.info(_("已退出移动状态. 当前状态: {a}.".format(a=dungState)))
                break
            if lastscreen is not None:
                gray1 = cv2.cvtColor(CutRoI(screen,[[650,25,225,225]]), cv2.COLOR_BGR2GRAY)
                gray2 = cv2.cvtColor(CutRoI(lastscreen,[[650,25,225,225]]), cv2.COLOR_BGR2GRAY)
                mean_diff = cv2.absdiff(gray1, gray2).mean()/255
                logger.debug(f"移动停止检查:{mean_diff:.2f}")
                if mean_diff < 0.1:
                    dungState = None
                    logger.info(_("已退出移动状态. 进行状态检查..."))
                    break
            lastscreen = screen
        return dungState
    def StateMapSearch(targetInfo):
        normalPlace = ["harken","chest","position","Bharken"]
        target = os.path.basename(os.path.normpath(targetInfo.target))
        # 地图已经打开.
        map = ScreenShot()

        if CheckIf(map,"tooPoorToReadTheMap"):
            logger.info(_("在暴风雪中."))
            Press(CheckIf(map,"dungFlag",[[833-50, 287-50,100,100]]))
            return StateMoving_CheckStop(target),"FAIL"
    
        if not CheckIf(map,"mapFlag"):
            logger.info(_("没有检测到地图."))
            return None,"FAIL" # 发生了其他错误

        if quest._FloorCheck is not None:
            if not CheckFloorName(map,quest._FloorCheck):
                logger.error("楼层错误.")
                return None, "WRONGFLOOR"

        try:
            searchResult = StateMap_FindSwipeClick(targetInfo)
        except KeyError as e:
            logger.info(_("错误: {a}".format(a=e))) # 一般来说这里只会返回"地图不可用
            return None, "FAIL"

        if searchResult == None:
            if target == "chest":
                logger.info(_("没有找到宝箱.\n停止检索宝箱."))
                return DungeonState.Map,  "DONE"
            elif (target == "position" or target.startswith("stair")):
                logger.info(_("已经抵达目标地点或目标楼层."))
                return DungeonState.Map,  "DONE"
            else:
                # 这种时候我们认为真正失败了. 所以不弹出.
                # 当然, 更好的做法时传递finish标识()
                logger.info(_("未找到目标{a}.".format(a=target)))
                return DungeonState.Map,  "FAIL"
        else:
            if target in normalPlace or target.endswith("_quit") or target.startswith("stair"):
                Press(searchResult)
                Press([136,1431]) # automove
                if target == "position" and quest._NOROUTE_DONE:
                    # For cells that cannot be stood on (e.g. teleporters), clicking the same cell again after the teleport makes the game report "route cannot be found".
                    # If walking is interrupted by combat, a chest or post-combat recovery, StateDungeon presses resume to continue (see CheckIf_ResumeEnabled for a dimmed resume button).
                    Sleep(1)
                    if CheckIf(ScreenShot(),"theRouteToTheDestinationCannotBeFound"):
                        logger.info(_("找不到前往目标地点的路径, 判定该定点已完成."))
                        return DungeonState.Map, "DONE"
                return StateMoving_CheckStop(target),"FAIL"
            else:
                if (CheckIf_FocusCursor(ScreenShot(),target)): #注意 这里通过二次确认 我们可以看到目标地点 而且是未选中的状态
                    logger.info(_("经过对比中心区域, 确认没有抵达."))
                    Press(searchResult)
                    Press([136,1431]) # automove
                    return StateMoving_CheckStop(target), "FAIL"
                else:
                    logger.info(_("经过对比中心区域, 判断为抵达目标地点."))
                    return DungeonState.Map, "DONE"
        return DungeonState.Map, False
    def StateChest():
        nonlocal runtimeContext
        availableChar = [0, 1, 2, 3, 4, 5]
        disarm = [515,929]  # 527,920会按到接受死亡 515,930会按到技能 445,1050还是会按到技能
        haveBeenTried = False

        if runtimeContext._TIME_CHEST==0:
            runtimeContext._TIME_CHEST = time.time()
        
        if (not quest._SPECIALJUNK) and setting.QUICK_DISARM_CHEST:
            if Press(CheckIf(ScreenShot(),"chestFlag")):
                Sleep(1)
                whowillopenit = setting.WHO_WILL_OPEN_IT - 1
                pos = [258+(whowillopenit%3)*258, 1161+((whowillopenit)//3)%2*184]
                Press(pos)
                Sleep(0.2)
                Press(pos)
                Sleep(0.2)
                Press(pos)
                Sleep(1)
                for underscore in range(30):
                    Press(disarm)
                    Sleep(0.2)
                for underscore in range(3):
                    Press([1,1])
                    Press(disarm)

        while 1:
            FindCoordsOrElseExecuteFallbackAndWait(
                ["dungFlag","combatActive","chestOpening","whowillopenit","RiseAgain", "ambush"],
                # A quest dialogue (e.g. the Sand Shadow Cave password) can appear right after the chest opens.
                [[1,1],"chestFlag"] + list(quest._SPECIALDIALOGOPTION or []),
                1)
            scn = ScreenShot()

            if CheckIf(scn,"whowillopenit"):
                while 1:
                    pointSomeone = setting.WHO_WILL_OPEN_IT - 1
                    if (pointSomeone != -1) and (pointSomeone in availableChar) and (not haveBeenTried):
                        whowillopenit = pointSomeone # 如果指定了一个角色并且该角色可用并且没尝试过, 使用它
                    else:
                        whowillopenit = random.choice(availableChar) # 否则从列表里随机选一个
                    pos = [258+(whowillopenit%3)*258, 1161+((whowillopenit)//3)%2*184]
                    # logger.info(f"{availableChar},{pos}")
                    if CheckIf(scn,"chestfear",[[pos[0]-125,pos[1]-82,250,164]]):
                        if whowillopenit in availableChar:
                            availableChar.remove(whowillopenit) # 如果发现了恐惧, 删除这个角色.
                    else:
                        Press(pos)
                        Sleep(1.5)
                        if quest._SPECIALJUNK:
                            disarm_time = 1
                        else:
                            disarm_time = 8
                        for underscore in range(disarm_time):
                            t = time.time()
                            Press(disarm)
                            if time.time()-t<0.3:
                                Sleep(0.3-(time.time()-t))
                                
                        break
                if not haveBeenTried:
                    haveBeenTried = True

            if CheckIf(scn,"chestOpening"):
                Sleep(1)
                if quest._SPECIALJUNK:
                    FindCoordsOrElseExecuteFallbackAndWait(
                        ["dungFlag","combatActive","chestFlag","RiseAgain",quest._SPECIALJUNK], 
                        [disarm],
                        2)
                    if CheckIf(ScreenShot(),quest._SPECIALJUNK):
                        FindCoordsOrElseExecuteFallbackAndWait(
                            ["dungFlag","combatActive","chestFlag","RiseAgain"],
                            [disarm,disarm,disarm,disarm,disarm,disarm,disarm,disarm],
                            1)
                        ChangeQuest(quest._SPECIALJUNK_CALLBACK)
                else:
                    FindCoordsOrElseExecuteFallbackAndWait(
                        ["dungFlag","combatActive","chestFlag","RiseAgain"],
                        [disarm,disarm,disarm,disarm,disarm,disarm,disarm,disarm],
                        1)

            if CheckIf(scn,"RiseAgain"):
                RiseAgainReset(reason = "chest")
                return None
            
            # 在图像识别的时候保持截图是最新的
            scn = ScreenShot()
            if CheckIf(scn,"dungFlag",[[833-50, 287-50,100,100]]):
                return DungeonState.Dungeon
            if CheckIf(scn, "ambush"):
                logger.info("开箱子然后遇到怪物还是善恶, 你这什么运气啊.")
                return None
            if StateCombatCheck(scn):
                return DungeonState.Combat
            
            TryPressRetry(scn)
    def StateDungeon(originalTargetInfoList : list[TargetInfo], keepProgress = False, continuing = False):
        # By default every call works on its own copy, so a restart re-runs the whole list.
        # With keepProgress the caller's list is used directly: finished targets stay removed across restarts.
        # A call is taken for entering the dungeon (recovery first, strategy reload) unless it is "continuing" the
        # previous one, for a caller that walks on inside the dungeon after doing something in between.
        targetInfoList = originalTargetInfoList if keepProgress else copy.deepcopy(originalTargetInfoList)
        gameFrozen_StateNoneScreenHistory = []
        gameFrozen_StateMapCounter = 0
        GAMEFROZEN_STATEMAPLIMIT = 20+20*len(targetInfoList)
        dungState = None
        shouldRecover = False
        pendingCombatEvent = False
        pendingChestEvent = False

        nonlocal runtimeContext
        runtimeContext.TASK_STEP_INDEX = (len(quest._TARGETINFOLIST) - len(targetInfoList)) if keepProgress else 0
        def TargetPointComplete():
            logger.info(f"任务点完成: {targetInfoList[0].target} {targetInfoList[0].roi if targetInfoList[0].target!='chest' else ''}")

            targetInfoList.pop(0)
            runtimeContext.TASK_STEP_INDEX += 1
            runtimeContext._RESTARTS_WITHOUT_PROGRESS = 0

            if setting.TASK_POINT_STRATEGY.get("overall_strategy", "") == "自定义任务点策略":
                logger.info(f"由于面板设置, 切换到新任务点对应的策略.")
                ReloadStrategy()
            return
        
        runtimeContext.NEED_RECOVER_WHEN_BEGINNING = not continuing
        runtimeContext._RESUMERE_TRY_COUNTER = 0 # 刚进入地下城, 重置resume连点计数.

        if not continuing and runtimeContext.CURRENT_STRATEGY.get("need_reload_when_dungeon_begins", False) == True:
            logger.info("由于面板设置, 在进入副本时重置了战斗策略.")
            ReloadStrategy()
        
        ##############################################
        while 1:
            logger.info("----------------------")
            if GlobalStopEvent.is_set():
                raise StopRequested()
            logger.info(_("当前状态(地下城): {a}".format(a=dungState)))

            match dungState:
                case None:
                    s, dungState,scn = IdentifyState()
                    if (s == State.Inn) or (dungState == DungeonState.Quit):
                        logger.info(_("离开地下城(退出状态)"))
                        logger.debug(_(f"本次地下城打开地图次数{gameFrozen_StateMapCounter}"))
                        break

                    gameFrozen_StateNoneScreenHistory, result = GameFrozenCheck(gameFrozen_StateNoneScreenHistory,scn)
                    if result:
                        logger.info(_("由于画面卡死, 在state:None中重启."))
                        restartGame()
                    MAXTIMEOUT = 400
                    if (runtimeContext._TIME_CHEST != 0 ) and (time.time()-runtimeContext._TIME_CHEST > MAXTIMEOUT):
                        logger.info(_("由于宝箱用时过久, 在state:None中重启."))
                        restartGame()
                    if (runtimeContext._TIME_COMBAT != 0) and (time.time()-runtimeContext._TIME_COMBAT > MAXTIMEOUT):
                        logger.info(_("由于战斗用时过久, 在state:None中重启."))
                        restartGame()
                case DungeonState.Quit:
                    logger.info(_("离开地下城(退出状态)"))
                    logger.debug(_(f"本次地下城打开地图次数{gameFrozen_StateMapCounter}"))
                    break
                case DungeonState.Dungeon:
                    Press([1,1])
                    ########### 重置战斗策略
                    if (runtimeContext._TIME_COMBAT !=0) \
                        and (runtimeContext.CURRENT_STRATEGY.get("need_reload_when_combat_begins", False) == True):

                        logger.error("由于面板设置, 在战斗开始前重置了战斗策略.")
                        ReloadStrategy()
                    ########### TIMER
                    if (runtimeContext._TIME_CHEST !=0) or (runtimeContext._TIME_COMBAT!=0):
                        spend_on_chest = 0
                        if runtimeContext._TIME_CHEST !=0:
                            spend_on_chest = time.time()-runtimeContext._TIME_CHEST
                            runtimeContext._TIME_CHEST = 0
                        spend_on_combat = 0
                        if runtimeContext._TIME_COMBAT !=0:
                            spend_on_combat = time.time()-runtimeContext._TIME_COMBAT
                            runtimeContext._TIME_COMBAT = 0
                        logger.info(f"粗略统计: 宝箱{spend_on_chest:.2f}秒, 战斗{spend_on_combat:.2f}秒.")
                        if (spend_on_chest!=0) and (spend_on_combat!=0):
                            if spend_on_combat>spend_on_chest:
                                runtimeContext._TIME_COMBAT_TOTAL = runtimeContext._TIME_COMBAT_TOTAL + spend_on_combat-spend_on_chest
                                runtimeContext._TIME_CHEST_TOTAL = runtimeContext._TIME_CHEST_TOTAL + spend_on_chest
                            else:
                                runtimeContext._TIME_CHEST_TOTAL = runtimeContext._TIME_CHEST_TOTAL + spend_on_chest-spend_on_combat
                                runtimeContext._TIME_COMBAT_TOTAL = runtimeContext._TIME_COMBAT_TOTAL + spend_on_combat
                        else:
                            runtimeContext._TIME_COMBAT_TOTAL = runtimeContext._TIME_COMBAT_TOTAL + spend_on_combat
                            runtimeContext._TIME_CHEST_TOTAL = runtimeContext._TIME_CHEST_TOTAL + spend_on_chest
                    ########### RECOVER
                    if pendingChestEvent:
                        logger.info(_("处理已完成的宝箱事件."))
                        runtimeContext._COUNTERCHEST+=1
                        runtimeContext._RESUMERE_TRY_COUNTER = 0 # 完成宝箱后重置resume连点计数.
                        pendingChestEvent = False
                        MarkChestOrCombat()
                        if setting.DO_CHEST_RECOVER:
                            logger.info(_("由于面板配置, 进行开启宝箱后恢复."))
                            shouldRecover = True
                        else:
                            logger.info(_("由于面板配置, 跳过了开启宝箱后恢复."))
                    if pendingCombatEvent:
                        logger.info(_("处理已完成的战斗事件."))
                        runtimeContext._COUNTERCOMBAT+=1
                        runtimeContext._RESUMERE_TRY_COUNTER = 0 # 完成战斗后重置resume连点计数.
                        pendingCombatEvent = False
                        MarkChestOrCombat()
                        if (setting.DO_COMBAT_RECOVER):
                            logger.info(_("由于面板配置, 进行战后恢复."))
                            shouldRecover = True
                        else:
                            logger.info(_("由于面板配置, 跳过了战后恢复."))
                    if setting.RECOVER_WHEN_BEGINNING and runtimeContext.NEED_RECOVER_WHEN_BEGINNING:
                        shouldRecover = True
                        runtimeContext.NEED_RECOVER_WHEN_BEGINNING = False
                        logger.info(_("由于面板配置, 在刚进入地下城时进行恢复."))
                    if setting.RECOVER_AFTER_REST and runtimeContext.NEED_RECOVER_WHEN_REST:
                        shouldRecover = True
                        runtimeContext.NEED_RECOVER_WHEN_REST = False
                        logger.info(_("由于面板配置, 在休息后进行恢复."))
                    if runtimeContext._RECOVERAFTERREZ == True:
                        shouldRecover = True
                        runtimeContext._RECOVERAFTERREZ = False
                    if shouldRecover:
                        for undrscore in range(3):
                            Press([1,1])
                            Sleep(0.1)
                        counter_trychar = -1
                        counter_wait = 0
                        while 1:
                            counter_trychar += 1
                            scn=ScreenShot()
                            if (CheckIf(scn,"dungFlag",[[833-50, 287-50,100,100]]) and not CheckIf(scn,"mapFlag")) and (counter_trychar <=30):
                                Press([36+(counter_trychar%3)*286,1425])
                                Sleep(2)
                                continue
                            elif CheckIf(scn:=ScreenShot(),"trait",[[20, 1282, 141, 98]]):
                                if CheckIf(scn,"story", [[676,800,220,108]]):
                                    Press([725,850])
                                else:
                                    Press([830,850])
                                Sleep(1)
                                FindCoordsOrElseExecuteFallbackAndWait(["recover","combatActive",],[833,843],1)
                                if CheckIf(ScreenShot(),"recover"):
                                    Sleep(1.5)
                                    Press([600,1200])
                                    Sleep(1)
                                    for underscore in range(5):
                                        t = time.time()
                                        PressReturn()
                                        if time.time()-t<0.3:
                                            Sleep(0.3-(time.time()-t))
                                    # The healing animation can swallow the back presses above; keep going back
                                    # until the dungeon screen is visible again.
                                    for underscore in range(10):
                                        Sleep(1.5)
                                        if CheckIf(ScreenShot(),"dungFlag",[[833-50, 287-50,100,100]]):
                                            # The party cards are on screen: put back the positions a fight or a chest shuffled.
                                            RestorePartyPositions()
                                            break
                                        PressReturn()
                                    shouldRecover = False
                                    break
                            elif counter_wait < 5:
                                # The character panel may still be animating in; wait a few seconds and look again
                                # instead of aborting with the panel left open.
                                counter_wait += 1
                                Sleep(1)
                                continue
                            else:
                                logger.info(_("自动回复异常, 中止本次回复."))
                                break
                    ########### 防止卡空气墙
                    if setting.BYPASS_THE_WALL:
                        if (not runtimeContext._BYPASSAFTERRESTART) and (quest._TYPE == "dungeon"): # 加入类别判断以避免干扰任务流程
                            logger.info("防止卡空气墙, 右转后左右走.")
                            DeviceShell(f"input swipe 300 950 600 950")
                            Sleep(1)
                            Press([27,950])
                            Sleep(1)
                            Press([853,950])

                            runtimeContext._BYPASSAFTERRESTART = True
                    ########### 尝试resume
                    not_moving = False
                    if runtimeContext._RESUMEAVAILABLE and (resumePos := CheckIf_ResumeEnabled(ScreenShot())):
                        runtimeContext._RESUMERE_TRY_COUNTER += 1
                        if runtimeContext._RESUMERE_TRY_COUNTER > 20:
                            logger.info(_("连续点击resume超过20次, 疑似卡住. 重启游戏."))
                            restartGame()
                        logger.info(_("resume可用. 使用resume."))
                        Press(resumePos)
                        lastscreen = ScreenShot()
                        
                        # resume的移动状态检测
                        for counter in range(30):
                            Sleep(3)
                            underscore, dungState,screen = IdentifyState()
                            if dungState != DungeonState.Dungeon:
                                logger.info(_("已退出移动状态. 当前状态为{a}.".format(a=dungState)))
                                not_moving = True
                            elif lastscreen is not None:
                                gray1 = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
                                gray2 = cv2.cvtColor(lastscreen, cv2.COLOR_BGR2GRAY)
                                mean_diff = cv2.absdiff(gray1, gray2).mean()/255
                                logger.debug(f"移动停止检查:{mean_diff:.2f}")
                                if mean_diff < 0.1:
                                    runtimeContext._RESUMEAVAILABLE = False
                                    logger.info(_("已退出移动状态. 当前状态为{a}.".format(a=dungState)))
                                    not_moving = True
                                lastscreen = screen
                            if counter == 29:
                                # 转圈可能 重启.
                                restartGame()
                            if not_moving:
                                break
                    ########### 如果resume失败且为退出:
                    if dungState == DungeonState.Quit:
                        logger.info(_("离开地下城(退出状态)"))
                        break
                    ########### 如果resume失败且为地下城
                    if dungState == DungeonState.Dungeon:
                        dungState = DungeonState.Map
                case DungeonState.Map:
                    # The altar's Travel button was pressed (see IdentifyState): the travel target is finished, continue with the next floor.
                    if runtimeContext._TRAVEL_DONE:
                        runtimeContext._TRAVEL_DONE = False
                        if targetInfoList and targetInfoList[0].target == "travel":
                            TargetPointComplete()
                    ########### 卡死检测
                    gameFrozen_StateMapCounter +=1
                    if gameFrozen_StateMapCounter > GAMEFROZEN_STATEMAPLIMIT:
                        logger.info(_("多次访问地图, 认为游戏卡死. 重启游戏."))
                        gameFrozen_StateMapCounter = 0
                        restartGame()
                    ########### 不打开地图, 执行自动任务
                    def startAuto():
                        if targetInfoList[0] and (targetInfoList[0].target =="stay"):
                            Sleep(2)
                            return None
                        
                        if targetInfoList[0] and ((tar:=targetInfoList[0].target) in ["chest_auto","mark_auto", "leaveDung", "travel"]):
                            # "travel" walks to the exit like "leaveDung", but presses the altar's Travel button at position roi instead of Return.
                            runtimeContext._TRAVEL = targetInfoList[0].roi if tar == "travel" else None
                            iconName = "leaveDung" if tar == "travel" else tar
                            lastscreen = ScreenShot()

                            if CheckIf(lastscreen,"mapFlag") and (not CheckIf(lastscreen,"leaveDung",[[720,250,150,180]])):
                                logger.info(_("地图已经打开."))
                                PressReturn()
                                Sleep(1)
                                lastscreen = ScreenShot()

                            if not CheckIf(lastscreen,"map_up_arrow",[[745, 402, 33, 30]]):
                                logger.info("快捷菜单没有打开.")
                                Press([762,346]) # 认为是没有展开菜单
                                Sleep(2)
                                lastscreen = ScreenShot()
                                if not CheckIf(lastscreen,"map_up_arrow",[[745, 402, 33, 30]]):
                                    return None # 如果我们两次检测失败, 认为发生了异常

                            if tar == "chest_auto":
                                if not CheckIf(MinusImage(lastscreen,90,90,90),"chest_auto_minus",[[811,340, 41, 30]]): # 在亮度下降90的情况下看看还能否匹配按钮. 如果按钮是灰的, 此时会不可见.
                                    logger.info('宝箱按钮不可用.')
                                    return DungeonState.Map

                            if tar == "mark_auto":
                                if not CheckIf(MinusImage(lastscreen,90,90,90),"mark_auto_minus",[[728, 323, 66, 70]]): # 在亮度下降90的情况下看看还能否匹配按钮. 如果按钮是灰的, 此时会不可见.
                                    logger.info('自动移动按钮不可用.')
                                    return DungeonState.Map

                            Press(CheckIf(ScreenShot(),iconName))
                            Sleep(1)
                                
                            if tar in ["mark_auto","chest_auto"]:
                                lastscreen = ScreenShot()
                                if CheckIf(lastscreen,"NoChestCanBeFound") or CheckIf(lastscreen,"theRouteToTheDestinationCannotBeFound"):
                                    TargetPointComplete()
                                    logger.info(_("退出自动搜索."))
                                    return DungeonState.Dungeon
                                lastscreen = ScreenShot()
                                if CheckIf(lastscreen,"NoChestCanBeFound") or CheckIf(lastscreen,"theRouteToTheDestinationCannotBeFound"):
                                    TargetPointComplete()
                                    logger.info(_("退出自动搜索."))
                                    return DungeonState.Dungeon

                            Sleep(1)
                            Press(CheckIf_ResumeEnabled(lastscreen)) # Press resume once right away, to cover the blizzard scenario.
                            return StateMoving_CheckStop(tar)
                        else:
                            return DungeonState.Map
                        
                        return DungeonState.Map

                    dungState = startAuto()
                    if (dungState != DungeonState.Map):
                        # 只有在少数情况下再继续执行, 其他情况重新判定
                        continue
                    ########### 不是自动任务, 开始搜索

                    Sleep(1)
                    Press([777,150])
                    Sleep(1)

                    dungState, ifTargetPointComplete = StateMapSearch(targetInfoList[0])

                    match ifTargetPointComplete:
                        case "DONE":
                            TargetPointComplete()
                        case "FAIL":
                            pass
                        case "WRONGFLOOR":
                            targetInfoList.insert(0, TargetInfo("leaveDung"))
                            # targetInfoList是复制的临时变量, 也就是每次退出stateDungeon就会重置, 因此可以放心修改.
                            # 由于错误楼层可以确信是在哈肯面前, 所以可以直接退出.

                    if (targetInfoList==None) or (targetInfoList == []):
                        logger.info(_("地下城目标完成. 地下城状态结束.(仅限任务模式.)"))
                        return True
                case DungeonState.Chest:
                    pendingChestEvent = True
                    dungState = StateChest()
                case DungeonState.Combat:
                    pendingCombatEvent =True
                    StateCombat()
                    dungState = None
    def StateAcceptRequest(request: str, pressbias:list = [0,0]):
        FindCoordsOrElseExecuteFallbackAndWait("Inn",[1,1],1)
        StateInn()
        Press(FindCoordsOrElseExecuteFallbackAndWait("guildRequest",["guild",[1,1]],1))
        Press(FindCoordsOrElseExecuteFallbackAndWait("guildFeatured",["guildRequest",[1,1]],1))
        for underscore in range(3):
            Sleep(1)
            DeviceShell(f"input swipe 150 1000 150 200")
        Sleep(2)
        pos = FindCoordsOrElseExecuteFallbackAndWait(request,["input swipe 150 200 150 250",[1,1]],1)
        if not CheckIf(ScreenShot(),"request_accepted",[[0,pos[1]-200,900,pos[1]+200]]):
            FindCoordsOrElseExecuteFallbackAndWait(["Inn","guildRequest"],[[pos[0]+pressbias[0],pos[1]+pressbias[1]],"return","leave",[1,1]],1)
            FindCoordsOrElseExecuteFallbackAndWait("Inn",["return","leave",[1,1]],1)
        else:
            logger.info(_("奇怪, 任务怎么已经接了."))
            FindCoordsOrElseExecuteFallbackAndWait("Inn",["return","leave",[1,1]],1)

    def QuestFarm_Bounty(name, target, chapter=None):
        nonlocal runtimeContext
        def resetBounty(target, chapter = None):
            FindCoordsOrElseExecuteFallbackAndWait(["guild","bounty/cursewheel"],[1,1],1)
            if CheckIf(ScreenShot(),"guild"):
                RestartableSequenceExecution(
                    # 万一程序重启/恢复时其实还停在地下城里, 要先触发leaveDung/returntotown回城,
                    # 而不是对着地下城画面空找guild一直重启.
                    lambda:Press(FindCoordsOrElseExecuteFallbackAndWait(["bounty/cursewheel","guildRequest"],["guild","leaveDung","returntotown","returnText","return",[1,1]],1)),
                    lambda:Sleep(2),
                    lambda:FindCoordsOrElseExecuteFallbackAndWait("bounty/cursewheel",["guild","guildRequest","close","bounty/Bounties","input swipe 600 1400 300 1400",[1,1]],1),
                )
            if pos:=CheckIf(ScreenShot(),"bounty/CompletionReported"):
                Sleep(1)
                Press(pos)
                FindCoordsOrElseExecuteFallbackAndWait("bounty/cursewheel",[1,1],1)
                Sleep(1)
            FindCoordsOrElseExecuteFallbackAndWait("cursedWheelTitle",["bounty/cursewheel",[1,1]],1)
            if chapter:
                Sleep(1)
                Press([100,1400])
                FindCoordsOrElseExecuteFallbackAndWait(chapter,["input swipe 600 1400 300 1400",[1,1]],1)
                Sleep(1)
                Press(CheckIf(ScreenShot(),chapter))
                Sleep(1)
            if not Press(CheckIf(ScreenShot(),target)):
                DeviceShell(f"input swipe 450 1200 450 200")
                Sleep(2)
                DeviceShell(f"input swipe 450 1200 450 200")
                Sleep(2)
                Press(FindCoordsOrElseExecuteFallbackAndWait(target,"input swipe 450 1200 450 1300",1))
            Sleep(1)
            Press(FindCoordsOrElseExecuteFallbackAndWait("bounty/reset",target,1))
            FindCoordsOrElseExecuteFallbackAndWait("Inn",["returntotown","returnText","leaveDung","return",[1,1]],1)

        while 1:
            if GlobalStopEvent.is_set():
                raise StopRequested()

            starttime = time.time()
            BeginRound()
            RestartableSequenceExecution(
                lambda: resetBounty(target, chapter)
            )
            RestartableSequenceExecution(
                lambda:StateEoT()
            )
            RestartableSequenceExecution(
                lambda:StateDungeon([TargetInfo("mark_auto"),
                                        TargetInfo("leaveDung")])
                )
            RestartableSequenceExecution(
                # 若游戏重启后其实还停在地下城(leaveDung按钮可见), 先点它退回去,
                # 而不是只按返回键空转直到"疑似卡死"又触发一次重启.
                lambda:FindCoordsOrElseExecuteFallbackAndWait("Inn",["returntotown","returnText","leaveDung","return",[1,1]],2)
            )
            RestartableSequenceExecution(
                lambda:StateInn()
                )
            RestartableSequenceExecution(
                lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("guildRequest",["guild","leaveDung","returntotown","returnText",[1,1]],1)),
                lambda:Sleep(2),
                lambda:FindCoordsOrElseExecuteFallbackAndWait("bounty/cursewheel",["guild","guildRequest","close","bounty/Bounties","input swipe 600 1400 300 1400",[1,1]],1),
            )
            Sleep(1)
            Press(CheckIf(ScreenShot(),"bounty/CompletionReported"))
            RestartableSequenceExecution(
                lambda:FindCoordsOrElseExecuteFallbackAndWait(["guild","bounty/cursewheel"],[1,1],1)
            )
            costtime = time.time()-starttime
            runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + costtime
            logger.info(
                _("第{a}次\"{name}\"完成. \n该次花费时间{b:.2f}s.\n总计用时{c:.2f}s.\n平均用时{d:.2f}".format(name=name, a=runtimeContext._COUNTERDUNG,b=costtime, c=runtimeContext._TOTALTIME, d=runtimeContext._TOTALTIME/runtimeContext._COUNTERDUNG)),
                summary=True,
                summary_data=DefaultSummaryDict(),
                summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
            )

    def DungeonFarm():
        nonlocal runtimeContext
        state = None
        while 1:
            logger.info("======================")
            Sleep(1)
            if GlobalStopEvent.is_set():
                raise StopRequested()
            logger.info(_("当前状态: {a}".format(a=state)))
            match state:
                case None:
                    def _identifyState():
                        nonlocal state
                        state=IdentifyState()[0]
                    RestartableSequenceExecution(
                        lambda: _identifyState()
                        )
                    logger.info(_("下一状态: {a}".format(a=state)))
                    runtimeContext._RESTARTS_WITHOUT_PROGRESS = 0
                    if state ==State.Quit:
                        logger.info(_("即将停止脚本..."))
                        break
                case State.Inn:
                    # 定时强制重启模拟器, 缓解长时间运行导致的内存泄漏.
                    if ShouldEmulatorRestart():
                        logger.info(_("距离上次重启模拟器已超过{a}小时, 强制重启模拟器.").format(a=setting.MAXIMUM_TIME_INTERVALS_BETWEEN_RESTARTING_EMU))
                        runtimeContext._CRASHCOUNTER = 0  # 计划内重启, 重置崩溃次数统计.

                        # restartGame 会重启模拟器并重新启动游戏, 最后抛出 RestartSignal.
                        # RestartableSequenceExecution 捕获后会重跑 lambda; 此时时间戳
                        # 已被刷新, ShouldEmulatorRestart() 返回 False, 不会重复重启.
                        RestartableSequenceExecution(
                            lambda: restartGame(force_restart_EMU=True))

                        # 模拟器重启后游戏回到标题界面, 重新做状态识别.
                        state = None
                        continue
                    RestartableSequenceExecution(
                        lambda:StateInn()
                        )
                    state = State.EoT
                case State.EoT:
                    RestartableSequenceExecution(
                        lambda:StateEoT()
                        )
                    state = State.Dungeon
                case State.Dungeon:
                    # 首次进入地下城
                    DungeonCompletionCounter()
                    logger.info(_("创建任务点列表."))
                    if quest._KEEP_PROGRESS:
                        targetInfoList = copy.deepcopy(quest._TARGETINFOLIST)
                    else:
                        targetInfoList = quest._TARGETINFOLIST.copy()
                    RestartableSequenceExecution(
                        lambda: StateDungeon(targetInfoList, keepProgress=quest._KEEP_PROGRESS)
                        )
                    state = None
        if setting._FINISHINGCALLBACK:
            setting._FINISHINGCALLBACK()
    def QuestFarm():
        nonlocal setting # 强制自动战斗 等等.
        nonlocal runtimeContext
        match setting.FARM_TARGET:
            case "7000G":
                total_time = 0
                while 1:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()

                    starttime = time.time()
                    runtimeContext._COUNTERDUNG += 1

                    logger.info(_("第一步: 时间跳跃..."))
                    # The princess route first (Impregnable Fortress Infiltration Operation), then the Basement Arrival.
                    RestartableSequenceExecution(
                        lambda: CursedWheelTimeLeap(target="InfiltrationOp",chapter = "cursedwheel_impregnableFortress")
                        )
                    Sleep(10)
                    RestartableSequenceExecution(
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["returntotown","returnText","leaveDung","blessing",[1,1]],2)
                        )
                    RestartableSequenceExecution(    
                        lambda: CursedWheelTimeLeap(target="FortressArrival",chapter = "cursedwheel_impregnableFortress")
                        )

                    Sleep(10)
                    logger.info(_("第二步: 返回要塞..."))
                    RestartableSequenceExecution(
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["returntotown","returnText","leaveDung","blessing",[1,1]],2)
                        )

                    logger.info(_("第三步: 前往王城..."))
                    RestartableSequenceExecution(
                        lambda:TeleportFromCityToWorldLocation("City_RoyalCityLuknalia", "input swipe 450 150 500 150"),
                        lambda:FindCoordsOrElseExecuteFallbackAndWait("guild",["City_RoyalCityLuknalia",[1,1]],1),
                        )

                    logger.info(_("第四步: 给我!(伸手)"))
                    stepMark = -1
                    def stepMain():
                        nonlocal stepMark
                        if stepMark == -1:
                            Press(FindCoordsOrElseExecuteFallbackAndWait("guild",[1,1],1))
                            Press(FindCoordsOrElseExecuteFallbackAndWait("7000G/illgonow",[1,1],1))
                            Sleep(15)
                            Press(FindCoordsOrElseExecuteFallbackAndWait("7000G/olddist",[1,1],2))
                            stepMark = 0
                        if stepMark == 0:
                            Sleep(4)
                            Press([1,1])
                            Press([1,1])
                            Sleep(8)
                            Press(FindCoordsOrElseExecuteFallbackAndWait("7000G/royalcapital",[1,1],2))
                            FindCoordsOrElseExecuteFallbackAndWait("intoWorldMap",[1,1],2)
                            stepMark = 1
                        if stepMark == 1:
                            FindCoordsOrElseExecuteFallbackAndWait("fastforward",[450,1111],0)
                            FindCoordsOrElseExecuteFallbackAndWait("intoWorldMap",["7000G/why",[1,1]],2)
                            stepMark = 2
                        if stepMark == 2:
                            FindCoordsOrElseExecuteFallbackAndWait("fastforward",[200,1180],0)
                            FindCoordsOrElseExecuteFallbackAndWait("intoWorldMap",["7000G/why",[1,1]],2)
                            stepMark = 3
                        if stepMark == 3:
                            FindCoordsOrElseExecuteFallbackAndWait("fastforward",[680,1200],0)
                            Press(FindCoordsOrElseExecuteFallbackAndWait("7000G/leavethechild",["7000G/why",[1,1]],2))
                            stepMark = 4
                        if stepMark == 4:
                            Press(FindCoordsOrElseExecuteFallbackAndWait("7000G/icantagreewithU",[1,1],1))
                            stepMark = 5
                        if stepMark == 5:
                            Press(FindCoordsOrElseExecuteFallbackAndWait("7000G/illgo",[[1,1],"7000G/olddist"],1))
                            Press(FindCoordsOrElseExecuteFallbackAndWait("7000G/noeasytask",[1,1],1))
                            FindCoordsOrElseExecuteFallbackAndWait("ruins",[1,1],1)
                    RestartableSequenceExecution(
                        lambda: stepMain()
                        )
                    costtime = time.time()-starttime
                    total_time += costtime
                    logger.info(
                        _("第{a}次\"7000G\"完成. 该次花费时间{b:.2f}, 每秒收益:{c:.2f}Gps.".format(a=runtimeContext._COUNTERDUNG, b=costtime, c=7000/costtime)),
                        summary=True,
                        summary_data={
                            "total_time": round(total_time, 2),
                            "complete_times": runtimeContext._COUNTERDUNG,
                            "col_2_text": _("金币"),
                            "col_2_counter": 7000 * runtimeContext._COUNTERDUNG,
                            "col_2_total_time": round(total_time, 2),
                            "col_3_text": "-",
                            "col_3_counter": 0,
                            "col_3_total_time": 0,
                        },
                        summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                    )
            case "fordraig":
                quest._SPECIALDIALOGOPTION = ["fordraig/thedagger","fordraig/InsertTheDagger"]
                while 1:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    BeginRound()
                    setting._SYSTEMAUTOCOMBAT = True
                    starttime = time.time()
                    logger.info(_("第一步: 诅咒之旅..."))
                    RestartableSequenceExecution(
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("cursedWheel",["ruins",[1,1]],1)),
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("Fordraig/Leap",["specialRequest",[1,1]],1)),
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("OK","leap",1)),
                        )
                    Sleep(15)

                    RestartableSequenceExecution(
                        lambda: logger.info(_("第二步: 领取任务.")),
                        lambda: StateAcceptRequest("fordraig/RequestAccept",[350,180])
                        )

                    logger.info(_("第三步: 进入地下城."))
                    TeleportFromCityToWorldLocation("fordraig/labyrinthOfFordraig","input swipe 450 150 500 150")
                    Press(FindCoordsOrElseExecuteFallbackAndWait("fordraig/Entrance",["fordraig/labyrinthOfFordraig",[1,1]],1))
                    FindCoordsOrElseExecuteFallbackAndWait("dungFlag",["fordraig/Entrance",[1,1]],1)

                    logger.info(_("第四步: 陷阱."))
                    RestartableSequenceExecution(
                        lambda:StateDungeon([
                            TargetInfo("position","左上",[721,448]),
                            TargetInfo("position","左上",[720,608])]), # 前往第一个陷阱
                        lambda:FindCoordsOrElseExecuteFallbackAndWait("dungFlag","return",1), # 关闭地图
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("fordraig/TryPushingIt",["input swipe 100 250 800 250",[400,800],[400,800],[400,800]],1)), # 转向来开启机关
                        )
                    logger.info("已完成第一个陷阱.")

                    RestartableSequenceExecution(
                        lambda:StateDungeon([
                            TargetInfo("stair_down","左上",[721,236]),
                            TargetInfo("position","左下", [240,921])]), #前往第二个陷阱
                        lambda:FindCoordsOrElseExecuteFallbackAndWait("dungFlag","return",1), # 关闭地图
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("fordraig/TryPushingIt",["input swipe 100 250 800 250",[400,800],[400,800],[400,800]],1)), # 转向来开启机关
                        )
                    logger.info(_("已完成第二个陷阱."))

                    RestartableSequenceExecution(
                        lambda:StateDungeon([
                            TargetInfo("position","左下",[33,1238]),
                            TargetInfo("stair_down","左下",[453,1027]),
                            TargetInfo("position","左下",[187,1027]),
                            TargetInfo("stair_teleport","左下",[80,1026])
                            ]), #前往第三个陷阱
                        )
                    logger.info(_("已完成第三个陷阱."))

                    StateDungeon([TargetInfo("position","左下",[508,1025])]) # 前往boss战门前
                    setting._SYSTEMAUTOCOMBAT = False
                    StateDungeon([TargetInfo("position","左下",[720,1025])]) # 前往boss战斗
                    setting._SYSTEMAUTOCOMBAT = True
                    StateDungeon([TargetInfo("stair_teleport","左上",[665,395])]) # 第四层出口
                    FindCoordsOrElseExecuteFallbackAndWait("dungFlag","return",1)
                    Press(FindCoordsOrElseExecuteFallbackAndWait("ReturnText",["leaveDung",[455,1200]],3.75)) # 回城
                    # 3.75什么意思 正常循环是3秒 有4次尝试机会 因此3.75秒按一次刚刚好.
                    Press(FindCoordsOrElseExecuteFallbackAndWait("City_RoyalCityLuknalia",["return",[1,1]],1)) # 回城
                    FindCoordsOrElseExecuteFallbackAndWait("Inn",[1,1],1)

                    costtime = time.time()-starttime
                    runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + costtime
                    logger.info(
                        _("第{a}次\"鸟剑\"完成. 该次花费时间{b:.2f}.".format(a=runtimeContext._COUNTERDUNG, b=costtime)),
                        summary=True,
                        summary_data=DefaultSummaryDict(),
                        summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                    )
            case "darkLight":
                gameFrozen_StateNoneScreenHistory = []
                dungState = None
                shouldRecover = False
                pendingCombatEvent = False
                pendingChestEvent = False
                while 1:
                    underscore, dungState,underscore = IdentifyState()
                    logger.info(dungState)
                    match dungState:
                        case None:
                            s, dungState,scn = IdentifyState()
                            if (s == State.Inn) or (dungState == DungeonState.Quit):
                                break
                            gameFrozen_StateNoneScreenHistory, result = GameFrozenCheck(gameFrozen_StateNoneScreenHistory,scn)
                            if result:
                                logger.info(_("由于画面卡死, 在state:None中重启."))
                                restartGame()
                            MAXTIMEOUT = 400
                            if (runtimeContext._TIME_CHEST != 0 ) and (time.time()-runtimeContext._TIME_CHEST > MAXTIMEOUT):
                                logger.info(_("由于宝箱用时过久, 在state:None中重启."))
                                restartGame()
                            if (runtimeContext._TIME_COMBAT != 0) and (time.time()-runtimeContext._TIME_COMBAT > MAXTIMEOUT):
                                logger.info(_("由于战斗用时过久, 在state:None中重启."))
                                restartGame()
                        case DungeonState.Dungeon:
                            Press([1,1])
                            ########### TIMER
                            if (runtimeContext._TIME_CHEST !=0) or (runtimeContext._TIME_COMBAT!=0):
                                spend_on_chest = 0
                                if runtimeContext._TIME_CHEST !=0:
                                    spend_on_chest = time.time()-runtimeContext._TIME_CHEST
                                    runtimeContext._TIME_CHEST = 0
                                spend_on_combat = 0
                                if runtimeContext._TIME_COMBAT !=0:
                                    spend_on_combat = time.time()-runtimeContext._TIME_COMBAT
                                    runtimeContext._TIME_COMBAT = 0
                                logger.info(f"粗略统计: 宝箱{spend_on_chest:.2f}秒, 战斗{spend_on_combat:.2f}秒.")
                                if (spend_on_chest!=0) and (spend_on_combat!=0):
                                    if spend_on_combat>spend_on_chest:
                                        runtimeContext._TIME_COMBAT_TOTAL = runtimeContext._TIME_COMBAT_TOTAL + spend_on_combat-spend_on_chest
                                        runtimeContext._TIME_CHEST_TOTAL = runtimeContext._TIME_CHEST_TOTAL + spend_on_chest
                                    else:
                                        runtimeContext._TIME_CHEST_TOTAL = runtimeContext._TIME_CHEST_TOTAL + spend_on_chest-spend_on_combat
                                        runtimeContext._TIME_COMBAT_TOTAL = runtimeContext._TIME_COMBAT_TOTAL + spend_on_combat
                                else:
                                    runtimeContext._TIME_COMBAT_TOTAL = runtimeContext._TIME_COMBAT_TOTAL + spend_on_combat
                                    runtimeContext._TIME_CHEST_TOTAL = runtimeContext._TIME_CHEST_TOTAL + spend_on_chest
                            ########### RECOVER
                            if pendingChestEvent:
                                logger.info(_("处理已完成的宝箱事件."))
                                runtimeContext._COUNTERCHEST+=1
                                pendingChestEvent = False
                                MarkChestOrCombat()
                                if setting.DO_CHEST_RECOVER:
                                    logger.info(_("由于面板配置, 进行开启宝箱后恢复."))
                                    shouldRecover = True
                                else:
                                    logger.info(_("由于面板配置, 跳过了开启宝箱后恢复."))
                            if pendingCombatEvent:
                                logger.info(_("处理已完成的战斗事件."))
                                runtimeContext._COUNTERCOMBAT+=1
                                pendingCombatEvent = False
                                MarkChestOrCombat()
                                if setting.DO_COMBAT_RECOVER:
                                    logger.info(_("由于面板配置, 进行战后恢复."))
                                    shouldRecover = True
                                else:
                                    logger.info(_("由于面板配置, 跳过了战后恢复."))
                            if shouldRecover:
                                Press([1,1])
                                FindCoordsOrElseExecuteFallbackAndWait( # 点击打开人物面板有可能会被战斗打断
                                    ["trait","combatActive","chestFlag","combatClose"],
                                    [[36,1425],[322,1425],[606,1425]],
                                    1
                                    )
                                if CheckIf(ScreenShot(),"trait"):
                                    Press([833,843])
                                    Sleep(1)
                                    FindCoordsOrElseExecuteFallbackAndWait(
                                        ["recover","combatActive"],
                                        [833,843],
                                        1
                                        )
                                    if CheckIf(ScreenShot(),"recover"):
                                        Sleep(1)
                                        Press([600,1200])
                                        for underscore in range(5):
                                            t = time.time()
                                            PressReturn()
                                            if time.time()-t<0.3:
                                                Sleep(0.3-(time.time()-t))
                                        shouldRecover = False
                            ########### light the dark light
                            Press(FindCoordsOrElseExecuteFallbackAndWait("darklight_lightIt","darkLight",1))
                        case DungeonState.Chest:
                            pendingChestEvent = True
                            dungState = StateChest()
                        case DungeonState.Combat:
                            pendingCombatEvent =True
                            StateCombat()
                            dungState = None
            case "manualSepDemon":
                RestartableSequenceExecution(
                    lambda: StateDungeon([TargetInfo("stair_2","左下",[827,547]),
                                         TargetInfo("harken","左下",None)]))
                
                PressReturn()
                PressReturn()
                StateInn()

                RestartableSequenceExecution(
                    lambda: CursedWheelTimeLeap(chapter="cursedwheel_dhi", target="BeautifulOre"))

                quest._EOT = [
                    ["town", "EOT"],
                    ["L1", "COS/COS"],
                    ["L2", "COS/COSB2F"]
                ]
                RestartableSequenceExecution(
                    lambda: StateEoT()
                    )
                
                RestartableSequenceExecution(
                    lambda: StateDungeon([TargetInfo("stair_3","左上",[720,822]),
                                         TargetInfo("position","左上",[79,447])]))

            case "LBC-oneGorgon":
                while 1:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    if runtimeContext._LAPTIME!= 0:
                        runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + time.time() - runtimeContext._LAPTIME
                        logger.info(
                            _("第{a}次三牛完成. 本次用时:{b}秒. 累计开箱子{c}, 累计战斗{d}, 累计用时{e}秒.".format(a=runtimeContext._COUNTERDUNG, b=round(time.time()-runtimeContext._LAPTIME,2),c=runtimeContext._COUNTERCHEST, d=runtimeContext._COUNTERCOMBAT, e=round(runtimeContext._TOTALTIME,2))),
                            summary=True,
                            summary_data=DefaultSummaryDict(),
                            summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                        )
                    runtimeContext._LAPTIME = time.time()
                    BeginRound()

                    RestartableSequenceExecution(
                        lambda: logger.info(_("第一步: 重置因果")),
                        lambda: CursedWheelTimeLeap("GhostsOfYore","LBC/symbolofalliance",[["LBC/EnaWasSaved",2,1,0]])
                        )
                    Sleep(10)
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第二步: 返回要塞")),
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["returntotown","returnText","leaveDung","blessing",[1,1]],2)
                        )
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第三步: 前往王城")),
                        lambda: TeleportFromCityToWorldLocation("City_RoyalCityLuknalia","input swipe 450 150 500 150"),
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("guild",["City_RoyalCityLuknalia",[1,1]],1),
                        )
               
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第四步: 领取任务")),
                        lambda: StateAcceptRequest("LBC/Request",[266,257]),
                    )
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第五步: 进入牛洞")),
                        lambda: TeleportFromCityToWorldLocation("LBC/LBC","input swipe 400 400 400 500")
                        )

                    Gorgon1 = TargetInfo("position","左上",[134,342])
                    Gorgon2 = TargetInfo("position","右上",[500,395])
                    Gorgon3 = TargetInfo("position","右下",[340,1027])
                    LBC_quit = TargetInfo("LBC/LBC_quit")
                    if setting.ACTIVE_REST:
                        RestartableSequenceExecution(
                            lambda: logger.info(_("第六步: 击杀一牛")),
                            lambda: StateDungeon([Gorgon1,LBC_quit])
                            )
                        RestartableSequenceExecution(
                            lambda: logger.info(_("第七步: 回去睡觉")),
                            lambda: StateInn()
                            )
                        RestartableSequenceExecution(
                            lambda: logger.info(_("第八步: 再入牛洞")),
                            lambda: TeleportFromCityToWorldLocation("LBC/LBC","input swipe 400 400 400 500")
                            )
                        RestartableSequenceExecution(
                            lambda: logger.info(_("第九步: 击杀二牛")),
                            lambda: StateDungeon([Gorgon2,Gorgon3,LBC_quit])
                            )
                    else:
                        logger.info("跳过回城休息.")
                        RestartableSequenceExecution(
                            lambda: logger.info(_("第六步: 连杀三牛")),
                            lambda: StateDungeon([Gorgon1,Gorgon2,Gorgon3,LBC_quit])
                            )
            case "SSC-goldenchest":
                while 1:
                    quest._SPECIALDIALOGOPTION = ["SSC/dotdotdot","SSC/shadow"]
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    if runtimeContext._LAPTIME!= 0:
                        runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + time.time() - runtimeContext._LAPTIME
                        logger.info(
                            _("第{a}次忍洞完成. 本次用时:{b}秒. 累计开箱子{c}, 累计战斗{d}, 累计用时{e}秒.".format(a=runtimeContext._COUNTERDUNG, b=round(time.time()-runtimeContext._LAPTIME,2),c=runtimeContext._COUNTERCHEST, d=runtimeContext._COUNTERCOMBAT, e=round(runtimeContext._TOTALTIME,2))),
                            summary=True,
                            summary_data=DefaultSummaryDict(),
                            summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                        )
                    runtimeContext._LAPTIME = time.time()
                    BeginRound()
                    def resetKarmaStep():
                        Press(FindCoordsOrElseExecuteFallbackAndWait("cursedWheel",["ruins",[1,1]],1))
                        Press(FindCoordsOrElseExecuteFallbackAndWait("SSC/Leap",["specialRequest",[1,1]],1))
                        # A greyed leap button (quest not accepted yet) never opens the confirmation dialog;
                        # skip the reset then instead of clicking until the restart limit is hit.
                        for _attempt in range(3):
                            Press(FindCoordsOrElseExecuteFallbackAndWait("leap","leap",1))
                            Sleep(2)
                            pos = CheckIf(ScreenShot(),"OK")
                            if pos:
                                Press(pos)
                                return
                        logger.info(_("跳跃按钮不可用, 跳过重置因果"))
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第一步: 重置因果")),
                        lambda: resetKarmaStep(),
                        )
                    Sleep(10)
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第二步: 前往王城")),
                        lambda: TeleportFromCityToWorldLocation("City_RoyalCityLuknalia","input swipe 450 150 500 150"),
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("guild",["City_RoyalCityLuknalia",[1,1]],1),
                        )
                    def stepThree():
                        FindCoordsOrElseExecuteFallbackAndWait("Inn",[1,1],1)
                        StateInn()
                        Press(FindCoordsOrElseExecuteFallbackAndWait("guildRequest",["guild",[1,1]],1))
                        Press(FindCoordsOrElseExecuteFallbackAndWait("guildFeatured",["guildRequest",[1,1]],1))
                        Sleep(1)
                        DeviceShell(f"input swipe 150 1300 150 200")
                        Sleep(2)
                        while 1:
                            pos = CheckIf(ScreenShot(),"SSC/Request")
                            if not pos:
                                DeviceShell(f"input swipe 150 200 150 250")
                                Sleep(1)
                            else:
                                Press([pos[0]+300,pos[1]+150])
                                break
                        # Accepting the request returns to the guild menu; leave it so the next step starts from the town
                        # instead of waiting there until the game gets restarted.
                        Press(FindCoordsOrElseExecuteFallbackAndWait("leave",[1,1],1))
                        FindCoordsOrElseExecuteFallbackAndWait("Inn",[1,1],1)
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第三步: 领取任务")),
                        lambda: stepThree()
                        )

                    RestartableSequenceExecution(
                        lambda: logger.info(_("第四步: 进入忍洞")),
                        lambda: TeleportFromCityToWorldLocation("SSC/SSC","input swipe 700 500 300 900")
                        )
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第五步: 关闭陷阱")),
                        lambda:FindCoordsOrElseExecuteFallbackAndWait("SSC/trapdeactived",["input swipe 450 1050 450 850",[445,721]],4),
                        lambda:FindCoordsOrElseExecuteFallbackAndWait("dungFlag",[1,1],1)
                    )
                    quest._SPECIALDIALOGOPTION = ["SSC/dotdotdot","SSC/shadow"]
                    RestartableSequenceExecution(
                        lambda: logger.info(_("第六步: 第一个箱子")),
                        lambda: StateDungeon([
                                TargetInfo("position",     "左上", [719,1088]),
                                TargetInfo("position",     "左上", [346,874]),
                                TargetInfo("chest",        "左上", [[0,0,900,1600],[640,0,260,1600],[506,0,200,700]]),
                                TargetInfo("chest",        "右上", [[0,0,900,1600],[0,0,407,1600]]),
                                TargetInfo("chest",        "右下", [[0,0,900,1600],[0,0,900,800]]),
                                TargetInfo("chest",        "左下", [[0,0,900,1600],[650,0,250,811],[507,166,179,165]]),
                                TargetInfo("SSC/SSC_quit", "右下", None)
                            ])
                        )
            case "gaintKiller":
                while 1:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    if runtimeContext._LAPTIME!= 0:
                        runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + time.time() - runtimeContext._LAPTIME
                        logger.info(
                            _("第{a}次巨人完成. 本次用时:{b}秒. 累计开箱子{c}, 累计战斗{d}, 累计用时{e}秒.".format(a=runtimeContext._COUNTERDUNG, b=round(time.time()-runtimeContext._LAPTIME,2),c=runtimeContext._COUNTERCHEST, d=runtimeContext._COUNTERCOMBAT, e=round(runtimeContext._TOTALTIME,2))),
                            summary=True,
                            summary_data=DefaultSummaryDict(),
                            summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                        )
                    runtimeContext._LAPTIME = time.time()
                    BeginRound()

                    quest._EOT = [
                        ["town", "EOT"],
                        ["L1", "impregnableFortress"],
                        ["L2", "fortressb7f"]
                    ]
                    RestartableSequenceExecution(
                        lambda: StateEoT()
                        )
                    
                    logger.info(_("跳过了巨人检测环节. 现在默认总是击杀灯怪."))
                    RestartableSequenceExecution(
                        lambda: StateDungeon([TargetInfo("position","左上",[560,928+54]),
                                              TargetInfo("harken2","左上")]),
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["returntotown","returnText","leaveDung","blessing",[1,1]],2)
                    )

                    
                    RestartableSequenceExecution(
                        lambda: StateInn()
                    )
            case "Scorpionesses":
                quest._EOT = [
                    ["town","EOT"],
                    ["L1","beginningAbyss"],
                    ["L2","B2FTemple"]
                ]
                QuestFarm_Bounty(name="悬赏:蝎女",target="bounty/Scorpionesses")
            case "WhoImperilHonor":
                quest._EOT = [
                    ["town","EOT"],
                    ["L1","DH"],
                    ["L2","DH-R9"]
                ]
                quest._SPECIALDIALOGOPTION = ["bounty/Slayhim"]
                QuestFarm_Bounty(name="悬赏:威胁荣誉",target="bounty/WhoImperilHonor", chapter="bounty/DH")
            case "FloralHoney":
                while 1:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()

                    starttime = time.time()
                    BeginRound()

                    logger.info(_("第一步: 时空跳跃..."))
                    RestartableSequenceExecution(
                        lambda: CursedWheelTimeLeap(chapter="cursedwheel_dhi", target="BeautifulOre")
                        )
                    Sleep(10)

                    logger.info(_("第二步: 前往第四章主城..."))
                    RestartableSequenceExecution(
                        lambda: TeleportFromCityToWorldLocation("City_DHI","input swipe 54 1346 302 1571"),
                        )

                    logger.info(_("第三步: 接取悬赏..."))
                    RestartableSequenceExecution(
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("guildRequest",["guild",[1,1]],1)),
                        lambda:Sleep(2),
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("bounty/Bounties",["guild","guildRequest","close","input swipe 600 1400 300 1400",[1,1]],1)),
                        lambda:FindCoordsOrElseExecuteFallbackAndWait("EdgeOfTown",["return","leave",[1,1]],1)
                        )

                    logger.info(_("第四步: 前往第四章7F, 9F, 并抵达9F目标位置..."))
                    quest._EOT = [
                        ["town", "EOT"],
                        ["L1", "DH"],
                        ["L2", "DH-R7", "input swipe 650 900 650 250"]
                    ]
                    RestartableSequenceExecution(
                        lambda: StateEoT()
                        )
                    quest._SPECIALDIALOGOPTION = ["FloralHoney/floral","FloralHoney/pay"]
                    RestartableSequenceExecution(
                        lambda: StateDungeon([
                            TargetInfo("stair_DH_R9","左上",[559, 714]),
                            TargetInfo("position","左下",[184, 922]),
                            TargetInfo("stair_DH_R7","右下",[334, 1236]),
                            ])
                        )

                    logger.info(_("第五步: 退出副本..."))
                    RestartableSequenceExecution(
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["returnText","return","leaveDung","returntotown","returntotown_DH","blessing",[1,1],],2)
                        )


                    costtime = time.time()-starttime
                    runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + costtime
                    logger.info(
                        _("第{a}次\"华蜜\"完成. \n该次花费时间{b:.2f}s.\n总计用时{c:.2f}s.\n平均用时{d:.2f}".format(a=runtimeContext._COUNTERDUNG,b=costtime, c=runtimeContext._TOTALTIME, d=runtimeContext._TOTALTIME/runtimeContext._COUNTERDUNG)),
                        summary=True,
                        summary_data=DefaultSummaryDict(),
                        summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                    )
            case "steeltrail":
                while 1:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()

                    starttime = time.time()
                    BeginRound()

                    RestartableSequenceExecution(
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("guildRequest",["guild",[1,1]],1)),
                        lambda:Press(FindCoordsOrElseExecuteFallbackAndWait("gradeexam",["guild","guildRequest","input swipe 600 1400 300 1400",[1,1]],1)),
                        lambda:FindCoordsOrElseExecuteFallbackAndWait("Steel","gradeexam",1)
                    )

                    pos = CheckIf(ScreenShot(),"Steel")
                    Press([pos[0]+366,pos[1]+258])
                    
                    quest._SPECIALDIALOGOPTION = ["ready","noneed"]
                    RestartableSequenceExecution(
                        lambda:StateDungeon([TargetInfo("mark_auto"),
                                    ])
                                  )
                    
                    RestartableSequenceExecution(
                        lambda:StateInn()
                        )
                    costtime = time.time()-starttime
                    runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + costtime
                    logger.info(
                        _("第{a}次\"钢试炼\"完成. \n该次花费时间{b:.2f}s.\n总计用时{c:.2f}s.\n平均用时{d:.2f}".format(a=runtimeContext._COUNTERDUNG,b=costtime, c=runtimeContext._TOTALTIME, d=runtimeContext._TOTALTIME/runtimeContext._COUNTERDUNG)),
                        summary=True,
                        summary_data=DefaultSummaryDict(),
                        summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                    )
            case "lovesleep":
                logger.info(_("开始睡觉."))
                t = time.time()
                for counter in range(9999):
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    RestartableSequenceExecution(
                            lambda:StateInn()
                            )
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    logger.info(
                        _("完成了{a}次旅店休息.\n总计用时{c:.2f}s.\n平均用时{d:.2f}s.").format(a=counter+1, c=time.time()-t, d=(time.time()-t)/(counter+1)),
                        summary=True,
                        summary_data={
                            "total_time": round(time.time()-t, 2),
                            "complete_times": counter+1,
                            "col_2_text": "-",
                            "col_2_counter": 0,
                            "col_2_total_time": 0,
                            "col_3_text": "-",
                            "col_3_counter": 0,
                            "col_3_total_time": 0,
                        },
                        summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                    )
            case "FFXI-Org":
                counter = {
                    "全改" : 0,
                    "下改" : 0,
                    "衔尾蛇": 0,
                    "精炼石": 0,
                    "改造石": 0,
                    "银矿石" : 0,
                    "特级矿石": 0,
                    "上级矿石": 0,
                    "中级矿石": 0,
                    "下级矿石": 0,
                    "某些无法判断的东西":0,

                    "其他": 0
                    }
                start_time = time.time()
                # ReassembleParty("FFXI/FFXIStone")
                resetBag = False
                trips = 0
                while 1:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()

                    if CheckIf(ScreenShot(), "accept_death_cursedWheel_timeLeap",[[334, 1372, 231, 78]]):
                        if setting.ACTIVE_TRIUMPH == True:
                            RestartableSequenceExecution(    
                                lambda: CursedWheelTimeLeap(chapter="cursedwheel_impregnableFortress", target="Triumph")
                            )
                        else:
                            RestartableSequenceExecution(    
                                lambda: CursedWheelTimeLeap(chapter="cursedwheel_dhi", target="BeautifulOre")
                            )
                        Sleep(30)
                        continue
                    
                    logger.info("进本!")
                    RestartableSequenceExecution(
                        lambda: StateEoT()
                        )
                    Sleep(2)

                    logger.info("前往矿点...")
                    RestartableSequenceExecution(
                        lambda: FindCoordsOrElseExecuteFallbackAndWait(["theRouteToTheDestinationCannotBeFound","openworldmap"],[[1,1],"mark_auto","donothing"],0.5)
                    )
                    scn = ScreenShot()
                    if CheckIf(scn,"openworldmap") or (not CheckIf(scn, "FFXI/org_position",[[692,68,140,140]])): # 因为theRouteToTheDestinationCannotBeFound是非持续性的, 所以不判断, 改为判断小地图
                        logger.info("看起来遇到了一些错误, 我们重新开始...")
                        continue
                    
                    def CheckState(scn):
                        if TryPressRetry(scn):
                            Sleep(1)
                            return "retry"
                        elif CheckIf(scn, "FFXI/receive",[[4,664,890,283]]):
                            vals = {
                                "特级矿石": CheckHow(scn,"FFXI/org_fine", [[4,664,890,283]]),
                                "上级矿石": CheckHow(scn,"FFXI/org_high", [[4,664,890,283]]),
                                "中级矿石": CheckHow(scn,"FFXI/org_mid", [[4,664,890,283]]),
                                "下级矿石": CheckHow(scn,"FFXI/org_low", [[4,664,890,283]]),
                                "精炼石": CheckHow(scn,"FFXI/org_refine", [[4,664,890,283]]),
                                "改造石": CheckHow(scn,"FFXI/org_alter", [[4,664,890,283]]),
                                "银矿石": CheckHow(scn,"FFXI/org_sliver", [[4,664,890,283]]),
                                "衔尾蛇": CheckHow(scn,"FFXI/org_ouro", [[4,664,890,283]]),
                                "下改": CheckHow(scn,"FFXI/org_lesser_full", [[4,664,890,283]]),
                                "全改": CheckHow(scn,"FFXI/org_full", [[4,664,890,283]]),

                            }
                            
                            if vals[best := max(vals, key=vals.get)] > 0.9:
                                logger.info(f"获得了{best}!")
                                counter[best]+=1
                                if best == "全改":
                                    logger.info("哇, 全改! 赶快截图保存下吧.")
                                    SaveImage(scn)
                            else:
                                SaveImage(scn)
                                logger.info(f"某些无法判断的东西...")
                                counter["某些无法判断的东西"]+=1
                            return "receive"
                        elif CheckIf(scn, "FFXI/nothingToDig",[[320,667,423,474]]) or CheckIf(scn, "FFXI/nothingToDig2",[[320,667,423,474]]):
                            return "end"
                        elif CheckIf(scn,"FFXI/needpickaxe",[[4,664,890,283]]):
                            return "pickaxe"

                        return "none"

                    while 1:
                        if GlobalStopEvent.is_set():
                            raise StopRequested()
                        
                        result = CheckState(ScreenShot())
                        if ("retry" in result) or ("receive" in result):
                            pass
                        elif "end" in result:
                            RestartableSequenceExecution(
                                lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("ReturnText",[[1,1],"leaveDung","donothing"],1))
                            )
                            logger.info(f"点击前截图判断为无矿可挖, 退出副本.")
                            break
                        elif "pickaxe" in result:
                            resetBag = True
                            RestartableSequenceExecution(
                                lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("ReturnText",[[1,1],"leaveDung","donothing"],1))
                            )
                            logger.info(f"点击前截图判断为无镐子可用, 退出副本.")
                            break

                        Press([450,600])
                        Sleep(0.5)

                        result = CheckState(ScreenShot())
                        if ("retry" in result) or ("receive" in result):
                            continue
                        elif "end" in result:
                            RestartableSequenceExecution(
                                lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("ReturnText",[[1,1],"leaveDung","donothing"],1))
                            )
                            logger.info(f"点击后截图判断为无矿可挖, 退出副本.")
                            break
                        elif "pickaxe" in result:
                            resetBag = True
                            RestartableSequenceExecution(
                                lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("ReturnText",[[1,1],"leaveDung","donothing"],1))
                            )
                            logger.info(f"点击后截图判断为无镐子可用, 退出副本.")
                            break
                        
                        Sleep(2)

                    if resetBag:
                        RestartableSequenceExecution(
                            lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("OpenWorldMap",[[1,1],"leaveDung","donothing"],1))
                        )
                        RestartableSequenceExecution(
                            lambda: TeleportFromDungeonToCity(*quest._RTT)
                        )

                        ReassembleParty("FFXI/FFXIStone")
                        resetBag = False

                    trips += 1
                    output_str = ""
                    for k,v in counter.items():
                        if v>0:
                            output_str += f"{k}:{v}个,"
                    output_str += f"\n累计用时:{(time.time()-start_time):.2f}."
                    summary_events = dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {})
                    summary_events.update({k: v for k, v in counter.items() if v > 0})
                    logger.info(
                        output_str,
                        summary=True,
                        summary_data={
                            "total_time": round(time.time()-start_time, 2),
                            "complete_times": trips,
                            "col_2_text": "-",
                            "col_2_counter": 0,
                            "col_2_total_time": 0,
                            "col_3_text": "-",
                            "col_3_counter": 0,
                            "col_3_total_time": 0,
                        },
                        summary_events=summary_events,
                    )
            case "sandman":
                sandman_complete = False
                
                setting.RE_ASSEMBLE_PARTY = False
                setting.BYPASS_THE_WALL = False
                counter = 0
                start_time = time.time()
                quest._FloorCheck = "stair_fortress3f"
                quest._EOT = [
                    ["town", "EOT"],
                    ["L1", "impregnableFortress"],
                    ["L2", "fortressb3f", "input swipe 650 250 650 900"]
                ]
                quest._SPECIALDIALOGOPTION = ["sandman/sandman_1",
                                              "sandman/sandman_2",
                                              "sandman/sandman_3",
                                              "sandman/sandman_bondmate"]
                def callback(option):
                    nonlocal sandman_complete
                    if option == "sandman/sandman_bondmate":
                        sandman_complete = True
                    return
                quest._SPECIALDIALOGOPTION_CALLBACK = callback
                quest._TARGETINFOLIST = [TargetInfo("position","左下",[133,814]),
                                         TargetInfo("position","左下",[238,1076]),
                                         TargetInfo("position","左下",[450,924]),
                                         TargetInfo("leaveDung")]

                
                while 1:
                    if GlobalStopEvent.is_set():
                        raise StopRequested()
                    
                    RestartableSequenceExecution(    
                        lambda: StateEoT()
                        )
                    RestartableSequenceExecution(
                        lambda: StateDungeon(quest._TARGETINFOLIST)
                        )
                    if sandman_complete:
                        sandman_complete = False
                        RestartableSequenceExecution(
                            lambda: FindCoordsOrElseExecuteFallbackAndWait("Inn",["return",[1,1]],1)
                            )
                        RestartableSequenceExecution(
                            lambda: StateInn()
                            )
                        RestartableSequenceExecution(    
                            lambda: CursedWheelTimeLeap(target="requestToRescueTheDuke",
                                                        chapter = "cursedwheel_impregnableFortress")
                            )
                        Sleep(10)
                        RestartableSequenceExecution(    
                            lambda: StateInn()
                            )
                        RestartableSequenceExecution(    
                            lambda: CursedWheelTimeLeap(target="Triumph",
                                                        chapter = "cursedwheel_impregnableFortress")
                            )
                        counter+=1
                        runtimeContext._TOTALTIME = runtimeContext._TOTALTIME + time.time() - start_time
                        logger.info(
                            f"已完成{counter}次沙人缘.\n用时{runtimeContext._TOTALTIME:.2f}秒.",
                            summary=True,
                            summary_data=DefaultSummaryDict(),
                            summary_events=dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {}),
                        )
                        break
            case "fishing":
                start_time = time.time()
                t = time.time()
                total_time = 0
                fish = 0
                failed_fishing = 0
                tick = 0
                bait_swaps = 0 # consecutive bait swaps without a cast in between
                # What to fish for follows the bait in use (resources/database.json, fish.baitTarget).
                # The water layer and the direction are drawn from the fish's ranges (fish.species) when a bait is read and kept
                # until the next bait; the swipes before the cast and the seconds the cast button is held follow from the direction
                # and the distance range (fish.cast).
                FISH_DATA = DATABASE["fish"]
                FISHING_CAST = FISH_DATA["cast"]
                FISH_SPECIES = {species["id"]: species for species in FISH_DATA["species"]}
                BAIT_NAME_TO_SETUP = tuple((bait["nameTemplate"], FISH_DATA["baitTarget"][bait_id])
                                           for bait_id, bait in FISH_DATA["baits"].items() if bait.get("nameTemplate"))
                BAIT_NAME_ROI = [[385, 712, 150, 68]] # The name of the selected bait in the change-tackle window, with a margin.
                BAIT_NAME_MIN_SCORE = 0.9 # Names of the worms differ by one character, a wrong one still scores about 0.78.
                BAIT_NAME_TEXT_LEVEL = 170 # Gray level above which a pixel is text: the picture behind the name changes per bait.
                fishing_setup = None # Id of the fish being fished for; None until a bait has been read.
                bait_read = False # False again whenever the bait may have changed (swap, digging).
                fishing_depth = back_swipes = cast_range = None # Drawn for the bait in use.
                applied_depth = None # The water layer the game is set to; None when unknown.
                first_pull_at = None
                # Reeling is turning the finger clockwise around the knob of the reel control (centre 450,1245): 8 points
                # of a circle, starting at the top.
                reel_circle = [(int(450 + 150 * math.sin(2 * math.pi * k / 8)), int(1245 - 150 * math.cos(2 * math.pi * k / 8)))
                               for k in range(8)]
                ################
                fishinfo = {}
                def CollectFishInfo(scn):
                    nonlocal fishinfo
                    vals_category = {
                            "鲈鱼": CheckHow(scn,"fishing/鲈鱼", [[0,1100,900,150]]),
                            "雅罗": CheckHow(scn,"fishing/雅罗", [[0,1100,900,150]]),
                            "鲶鱼": CheckHow(scn,"fishing/鲶鱼", [[0,1100,900,150]]),
                            "鳟鱼": CheckHow(scn,"fishing/鳟鱼", [[0,1100,900,150]]),
                            "鳗鱼": CheckHow(scn,"fishing/鳗鱼", [[0,1100,900,150]]),
                            "三文鱼": CheckHow(scn,"fishing/三文鱼", [[0,1100,900,150]]),
                            "杂鱼": CheckHow(scn,"fishing/杂鱼", [[0,1100,900,150]]),
                        }
                    if vals_category[best := max(vals_category, key=vals_category.get)] > 0.9:
                        logger.info(f"Caught {best}!")
                        fishinfo[best] = fishinfo.get(best, 0) + 1
                    else:
                        logger.info("Caught something unidentifiable...")
                        SaveImage(scn, prefix="unknown_fish")
                        fishinfo["未收录"] = fishinfo.get("未收录", 0) + 1
                    ################       

                    fish_order = list(vals_category.keys()) + ["未收录"]

                    parts = []

                    for fish in fish_order:
                        count = fishinfo.get(fish, 0)
                        if count:
                            parts.append(f"{fish} x{count}")

                    if parts:
                        return ", ".join(parts) + "."
                def SetFishingDepth(meters):
                    # Set the water layer in the fishing screen.
                    # The layer picker opens from the depth icon at the bottom right. It lists 1m, 2m, ... and a
                    # slow 53 px drag over 400 ms moves it by exactly one entry (a fast drag flings further).
                    # Drag down until it stops at 1m, drag up (meters - 1) entries, then press the confirm button.
                    Press([700, 1500])
                    Sleep(2)
                    for i in range(8):
                        DeviceShell("input swipe 450 1260 450 1500 500")
                        Sleep(1)
                    for i in range(meters - 1):
                        DeviceShell("input swipe 450 1420 450 1367 400")
                        Sleep(0.6)
                    Sleep(1)
                    Press([450, 1508])
                    Sleep(2)
                def ReadBaitSetup():
                    # Open the change-tackle window, read the name of the selected bait and close it. Returns the key of
                    # fish.baitTarget for that bait (a fish id), None when the name is not one of the known baits.
                    Press([516, 1529])
                    Sleep(2)
                    scn = ScreenShot()
                    def textMask(image):
                        return (cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) > BAIT_NAME_TEXT_LEVEL).astype(np.uint8) * 255
                    area = textMask(CutRoI(scn, BAIT_NAME_ROI))
                    scores = [(float(cv2.matchTemplate(area, textMask(LoadTemplateImage(template)), cv2.TM_CCOEFF_NORMED).max()), name, template)
                              for template, name in BAIT_NAME_TO_SETUP]
                    score, name, template = max(scores)
                    Press([450, 1388])
                    Sleep(2)
                    if score < BAIT_NAME_MIN_SCORE:
                        logger.info("The selected bait is not a known one, keeping the current setup.")
                        return None
                    logger.info(f"Bait: {template.split('/')[-1]} -> fish for {name}.")
                    return name
                def DrawFishingSetup(fish_id):
                    # Draw the water layer and the direction for a fish, and work out the cast seconds from its distance range.
                    nonlocal fishing_depth, back_swipes, cast_range
                    species = FISH_SPECIES[fish_id]
                    directions = FISH_DATA["enums"]["direction"]
                    depth = species["depths"][0]
                    fishing_depth = random.randint(depth["min_m"], depth["max_m"])
                    cells = {cell for span in species["directions"]
                             for cell in directions[directions.index(span["from"]):directions.index(span["to"]) + 1]}
                    candidates = [cell for cell in directions if cell in cells]
                    direction = random.choice(candidates)
                    back_swipes = FISHING_CAST["directionBackSwipes"][direction]
                    distances = next(entry for entry in species["distances"] if entry["bait_size"] in (None, "normal"))["ranges"]
                    ends = [FISHING_CAST["castSeconds"][end] for span in distances for end in (span["from"], span["to"])]
                    cast_range = (min(low for low, high in ends), max(high for low, high in ends))
                    logger.info(f"Fishing for {fish_id}: water layer {fishing_depth} m, direction {direction}, cast {cast_range[0]}-{cast_range[1]} s.")
                def BobberGone(scn):
                    area = CutRoI(scn,[[250,500,400,600]])
                    return Fishing_DetectBobber(area)[0] == [] and not Fishing_BobberVisible(area)
                def leaveFishingToTown():
                    # Quit the fishing screen, walk to the dungeon exit and return to town.
                    RestartableSequenceExecution(
                        lambda: FindCoordsOrElseExecuteFallbackAndWait("dungFlag",["fishing/quit","return",],1)
                        )
                    RestartableSequenceExecution(
                        lambda: StateDungeon([TargetInfo("position","右上",[818,928])])
                        )
                    if CheckIf(ScreenShot(),"intoWorldMap"):
                        Press([50,1535])
                    FindCoordsOrElseExecuteFallbackAndWait("Inn",["return",[1,1]],1)
                def goToFishing():
                    quest._EOT = [
                        ["town", "EOT"],
                        ["L1", "DH", "input swipe 650 250 650 900"],
                        ["L2", "DH-R6", "input swipe 650 250 650 900"]
                    ]
                    RestartableSequenceExecution(
                        lambda: StateEoT()
                        )
                    walkToFishSpot()
                def walkToFishSpot(continuing = False):
                    # continuing: the party is already inside the dungeon (it came back from digging worms).
                    RestartableSequenceExecution(
                        lambda: StateDungeon([TargetInfo("position","右上",[339,555])], continuing=continuing)
                        )
                    RestartableSequenceExecution(
                        lambda: Press(FindCoordsOrElseExecuteFallbackAndWait("fishing/startfishing",["mapFlag", "input swipe 450 900 450 600", [450,500]],1))
                        )
                ################
                while 1:
                    tick += 1
                    if GlobalStopEvent.is_set():
                        raise StopRequested()

                    scn = ScreenShot()
                    if TryPressRetry(scn):
                        logger.info("网络故障, 重试中......")
                        Sleep(1)
                        continue

                    if CheckIf(scn, "Inn"):
                        RestartableSequenceExecution(
                            lambda: goToFishing()
                            )
                        applied_depth = None
                        continue

                    if CheckIf(scn, "accept_death_cursedWheel_timeLeap",[[334, 1372, 231, 78]]):
                        RestartableSequenceExecution(    
                            lambda: CursedWheelTimeLeap(chapter="cursedwheel_dhi", target="BeautifulOre")
                        )
                        Sleep(30)
                        TeleportFromCityToWorldLocation("City_DHI", "input swipe 54 1346 302 1571")
                        Sleep(3)
                        continue

                    if CheckIf(scn, "fishing/cast"):
                        if not bait_read:
                            # Before the first cast, and after the bait changed: read the bait.
                            fish_id = ReadBaitSetup()
                            bait_read = True
                            if fish_id is None and fishing_setup is None:
                                fish_id = FISH_DATA["defaultTarget"] # Unknown bait on the very first look.
                            if fish_id is not None:
                                fishing_setup = fish_id
                                DrawFishingSetup(fish_id)
                            continue
                        if applied_depth != fishing_depth:
                            logger.info(f"设置水层: {fishing_depth}m.")
                            SetFishingDepth(fishing_depth)
                            applied_depth = fishing_depth
                            continue
                        if CheckIf(scn,"fishing/nobait",[[530,1469,120,120]]):
                            def _baitScore(name):
                                # A language may ship only the "x0" template; a digit template it lacks scores 0.
                                try:
                                    return CheckHow(scn,f"fishing/{name}",[[530,1469,120,120]])
                                except FileNotFoundError:
                                    return 0
                            nobait = _baitScore("nobait")
                            sixbait = _baitScore("6bait")
                            eightbait = _baitScore("8bait")
                            ninebait = _baitScore("9bait")
                            if (nobait > eightbait) and (nobait > ninebait) and (nobait > sixbait):
                                logger.info("没有鱼饵了...")
                                if bait_swaps < 2:
                                    # Another bait may still be held: open the tackle window (tap the bait icon at the
                                    # bottom of the fishing screen), pick the first bait slot and close the window.
                                    bait_swaps += 1
                                    bait_read = False
                                    logger.info("尝试在更换钓具里换一种鱼饵.")
                                    Press([516, 1529])
                                    Sleep(2)
                                    Press([175, 1135])
                                    Sleep(1)
                                    Press([450, 1388])
                                    Sleep(2)
                                else:
                                    # Swapping did not help: every bait is used up. Dig worms at both spots next to the
                                    # lake and fish on with them; when neither spot has a light spot, go back to town and
                                    # end the round.
                                    logger.info("All baits are used up, digging worms.")
                                    RestartableSequenceExecution(
                                        lambda: FindCoordsOrElseExecuteFallbackAndWait("dungFlag",["fishing/quit","return",],1)
                                        )
                                    dug = [DigWormsAt(spotIndex, continuing=True) for spotIndex in range(len(WORM_SPOTS))]
                                    if not any(dug):
                                        logger.info("No light spot at either spot, going back to town and ending the round.")
                                        RestartableSequenceExecution(
                                            lambda: leaveFishingToTown()
                                            )
                                        break
                                    logger.info("Worms dug, back to fishing.")
                                    bait_read = False
                                    RestartableSequenceExecution(
                                        lambda: walkToFishSpot(continuing=True)
                                        )
                                    bait_swaps = 0
                                continue

                        for i in range(FISHING_CAST["edgeSwipes"]):
                            DeviceShell(f"input swipe 50 1200 850 1200 100")
                        # The edge swipes reach the right edge of the view; back_swipes picks the cast direction.
                        for i in range(back_swipes):
                            DeviceShell(f"input swipe 850 1200 50 1200 100")
                        Sleep(1)
                        cast_seconds = random.uniform(*cast_range)
                        logger.info(f"Casting, holding {cast_seconds:.1f} s.")
                        bait_swaps = 0
                        DeviceShell(f"input swipe 400 1200 450 1250 {int(cast_seconds * 1000)}")
                        t = time.time()
                        first_pull_at = None
                        Sleep(10)
                        continue

                    if pos:=CheckIf(scn, "fishing/striking"):
                        if first_pull_at is not None and time.time()-first_pull_at>30:
                            logger.info("Still not hooked 30 s after the pull, reeling in to start over.")
                            failed_fishing += 1
                            first_pull_at = None
                            Press(pos)
                            Sleep(5)
                            continue
                        if time.time()-t>180:
                            logger.info("Nothing after 3 minutes, starting over.")
                            failed_fishing += 1
                            Press(pos)
                            Sleep(5)
                        # A bite keeps the bobber under and a nibble brings it back, so look at a second frame before pulling.
                        if BobberGone(scn) and BobberGone(ScreenShot()):
                            logger.info("拉杆!")
                            if first_pull_at is None:
                                first_pull_at = time.time()
                            DeviceShell(f"input swipe 450 700 450 50 100")
                            pulled_at = time.time()
                            while time.time() - pulled_at < 4 and not Fishing_IsReeling(ScreenShot()):
                                pass
                        else:
                            if tick % 15 == 0:
                                logger.info("等待着猎物...")
                            Sleep(1)
                        continue

                    if Press(CheckIf(scn, "fishing/CloseFishInfo")):
                        fish += 1
                        total_time = total_time + time.time() - t
                        t = 0
                        info = CollectFishInfo(scn)
                        summary_events = dict(getattr(runtimeContext, "_EVENT_COUNTERS", {}) or {})
                        for fish_name, count in fishinfo.items():
                            summary_events[fish_name] = count
                        logger.info(
                            f"已完成近端钓鱼{fish}次, 失败{failed_fishing}次.\n累计用时{time.time()-start_time:.2f}秒, 平均每条鱼用时{(time.time()-start_time)/fish:.2f}秒.\n{info}",
                            summary=True,
                            summary_data={
                                "total_time": round(time.time()-start_time, 2),
                                "complete_times": fish,
                                "col_2_text": "-",
                                "col_2_counter": 0,
                                "col_2_total_time": 0,
                                "col_3_text": "-",
                                "col_3_counter": 0,
                                "col_3_total_time": 0,
                            },
                            summary_events=summary_events,
                        )
                        Sleep(5)
                        continue

                    if Fishing_IsReeling(scn):
                        first_pull_at = None
                        # Reel in bursts of three circles, then hold the finger still and look at the tension: go on only
                        # when the rod is not bent into strong tension, otherwise keep holding until it eases.
                        REEL_CIRCLES_PER_BURST = 3
                        DeviceShell(f"input motionevent DOWN {reel_circle[0][0]} {reel_circle[0][1]}")
                        reel_started = time.time()
                        while time.time() - reel_started < 120 and not GlobalStopEvent.is_set():
                            for underscore in range(REEL_CIRCLES_PER_BURST):
                                for x, y in reel_circle:
                                    DeviceShell(f"input motionevent MOVE {x} {y}")
                            while time.time() - reel_started < 120 and not GlobalStopEvent.is_set():
                                scn = ScreenShot()
                                if not Fishing_IsReeling(scn):
                                    break
                                rod_tip_y = Fishing_RodTipY(scn)
                                logger.debug(f"Rod tip height: {rod_tip_y}")
                                if rod_tip_y is None or rod_tip_y >= ROD_TOO_BENT_TIP_Y:
                                    break
                            if not Fishing_IsReeling(scn):
                                break
                        DeviceShell(f"input motionevent UP {reel_circle[0][0]} {reel_circle[0][1]}")
                        continue

                    Sleep(1)
            case "test":
                pass
                    
        ##########################
        if setting._FINISHINGCALLBACK:
            setting._FINISHINGCALLBACK()
        return
    def Farm(set:FarmConfig):
        nonlocal quest
        nonlocal setting # 初始化
        nonlocal runtimeContext

        setting = set
        runtimeContext = RuntimeContext()

        try:
            Sleep(1)

            ReloadStrategy()

            ResetDevice()
            if runtimeContext.RESTART_EMU_TIMESTAMP is None:
                # 模拟器在脚本启动前已经在运行, 以脚本启动时间作为计时起点.
                runtimeContext.RESTART_EMU_TIMESTAMP = time.time()

            quest = LoadQuest(setting.FARM_TARGET)
            if quest:
                runtimeContext._LAPTIME = time.time()
                RestartableSequenceExecution(lambda: GoToQuestStartLocation())
                # The baseline is recorded once per run, for every task, so any fight or chest can be followed by a restore.
                if setting.ACTIVE_PARTY_POSITION_RESTORE and runtimeContext._PARTY_POSITION_BASELINE is None:
                    RestartableSequenceExecution(lambda: RecordInitialPartyPositions())
                # Every task starts with a rest; later rests follow REST_INTERVEL.
                RestartableSequenceExecution(lambda: StateInn(force_rest=True))

                if quest._TYPE =="dungeon":
                    DungeonFarm()
                else:
                    QuestFarm()
            else:
                if setting._FINISHINGCALLBACK:
                    setting._FINISHINGCALLBACK()
        except StopRequested:
            # 停止信号可能从任意一层循环抛出, 在这里统一收尾.
            logger.info(_("任务已停止."))
            if setting._FINISHINGCALLBACK:
                setting._FINISHINGCALLBACK()
        except TaskAborted:
            # 可预期的错误, 具体原因已由抛出位置记录, 这里不输出调用堆栈.
            logger.info(_("任务已中止."))
            if setting._FINISHINGCALLBACK:
                setting._FINISHINGCALLBACK()
    return Farm
