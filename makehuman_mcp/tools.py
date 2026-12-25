# -*- coding: utf-8 -*-
"""MCP 工具层:全部 mh_ 前缀,映射到插件 9_ai_mcp 的同名 op。

取值域速记(工具 docstring 里也会重复关键部分):
- 宏 modifier(0..1):Age 0=1岁/0.5=25岁/1=90岁;Gender 0=女/1=男;
  Height/Weight/Muscle/African/Asian/Caucasian 均 0..1
- 双侧 modifier(-1..1):名字含 -decr|incr 的,负=减小正=增大
- 单侧 modifier(0..1):其余常规滑条
- 相机:inclination 俯仰(度,0=平视,90=顶视),rotation 水平(度,0=正/180=背),
  zoom 0.25..15(1=全身默认),position [x,y,z] 平移钳 ±1
"""
import json
import time
import base64
import subprocess

from mcp.server.fastmcp import FastMCP, Image

from . import discovery
from .client import client, MHError, MHConnectionError

TIMEOUTS = {
    'ping': 8, 'get_status': 15,
    'list_modifiers': 20, 'get_modifier': 10,
    'set_modifiers': 60, 'set_macro': 60, 'reset_modifiers': 60, 'symmetry': 60,
    'set_camera': 10, 'camera_preset': 10, 'get_camera': 10,
    'screenshot': 60,
    'list_assets': 30, 'wear_asset': 60, 'remove_asset': 60, 'get_outfit': 10,
    'save_model': 60, 'load_model': 60, 'list_models': 10,
    'export_model': 300,  # glb 走 Blender 后台转换
    'list_plugins': 10, 'load_plugin': 30,
    'run_python': 120,
}

ASSET_TYPES = 'hair | clothes | eyes | eyebrows | eyelashes | teeth | tongue | skin | pose'

INSTRUCTIONS = """AI 捏人工作流建议:
1. mh_status 了解现状(含当前装扮);mh_list_modifiers 按组浏览可调滑条。
2. 捏脸用 mh_set_modifiers 批量提交(一次 applyAllTargets,比分次快得多);
   名字格式 group/name,先小组列表(macrodetails / body / breast / head / nose /
   mouth / eyes / ear / jaw / chin / neck / torso / arms / legs / feet / hands)。
3. mh_camera 定机位 + mh_screenshot 看效果,视觉闭环后 mh_save_model 存档。
4. 换装/发型/皮肤/姿势走 mh_list_assets + mh_wear_asset。
5. 成品导出 mh_export(format=glb 自动走 FBX→Blender→GLB 管线)。
修改不进 MakeHuman 撤销栈(Ctrl+Z 不可回退 AI 的改动),可重置或重载 .mhm 恢复。
连不上 MakeHuman 或导出失败时先调 mh_doctor(本地安装/补丁/配置诊断);首次使用先运行
`makehuman-mcp install` 部署插件与补丁。"""


def _fmt(data):
    if isinstance(data, (dict, list)):
        return json.dumps(data, ensure_ascii=False, indent=2)
    return str(data)


def build_mcp() -> FastMCP:
    mcp = FastMCP('makehuman', instructions=INSTRUCTIONS)

    # ------------------------------------------------------------------ 状态

    @mcp.tool()
    def mh_status() -> str:
        """查看 MakeHuman 连接状态:版本、身高、相机、当前装扮(发型/眼/服装/皮肤)、已加载插件、AI 桥监听状态。任何操作前先调它确认连接。"""
        return _fmt(client.request('get_status', timeout=TIMEOUTS['get_status']))

    @mcp.tool()
    def mh_doctor() -> str:
        """诊断本地安装与连接(不修改任何东西):MakeHuman 安装目录、插件部署与版本、glmodule.py 深度补丁、ai_mcp.cfg、converter/Blender 路径、AI 桥连通性。连不上 MakeHuman、启动失败或导出 GLB 失败时先调它。"""
        from .doctor import run_doctor

        return _fmt(run_doctor())

    @mcp.tool()
    def mh_start_makehuman() -> str:
        """启动 MakeHuman(DETACHED,不随本 MCP 退出)并等 AI 桥就绪(约 10-40 秒)。已在运行时直接返回。仅在连接失败后调用。自动探测 MakeHuman 安装目录(可用环境变量 MH_MAKEHUMAN_HOME 覆盖)。"""
        try:
            client.request('ping', timeout=TIMEOUTS['ping'])
            return 'MakeHuman AI 服务已在运行,无需启动。'
        except MHError:
            pass
        home = discovery.find_makehuman_home()
        if home is None:
            return ('找不到 MakeHuman 安装目录。请安装 MakeHuman Community 1.3.0,'
                    '或设置环境变量 MH_MAKEHUMAN_HOME 指向安装目录;也可先运行 '
                    '`makehuman-mcp doctor` 查看诊断。')
        pythonw = home / 'Python' / 'pythonw.exe'
        wrapper = home / 'mhstartwrapper.py'
        if not (pythonw.is_file() and wrapper.is_file()):
            return ('MakeHuman 安装目录 %s 不完整(缺 Python\\pythonw.exe 或 mhstartwrapper.py)。'
                    '请手动启动 MakeHuman,或运行 `makehuman-mcp doctor` 诊断。' % home)
        subprocess.Popen([str(pythonw), str(wrapper)],
                         creationflags=(subprocess.DETACHED_PROCESS
                                        | subprocess.CREATE_NEW_PROCESS_GROUP))
        for i in range(45):
            time.sleep(1)
            try:
                client.request('ping', timeout=3)
                return 'MakeHuman 已启动并就绪(等待 %d 秒)。' % (i + 1)
            except MHConnectionError:
                continue
            except MHError:
                continue
        return ('已拉起 MakeHuman,但 45 秒内 AI 桥未就绪。可能:插件 9_ai_mcp 未部署到'
                '安装目录 plugins\\,或 ai_mcp.cfg enabled=false。运行 `makehuman-mcp install` '
                '或 `makehuman-mcp doctor` 检查,看 makehuman.log 关键字 ai_mcp。')

    # ------------------------------------------------------------------ 捏脸

    @mcp.tool()
    def mh_list_modifier_groups() -> str:
        """列出全部 modifier 分组名(set_modifiers 的 group 前缀,如 macrodetails/head/nose)。"""
        data = client.request('list_modifiers', {'limit': 1},
                              timeout=TIMEOUTS['list_modifiers'])
        return _fmt({'groups': data.get('groups'), 'total_modifiers': data.get('total')})

    @mcp.tool()
    def mh_list_modifiers(group: str = None, search: str = None, limit: int = 200) -> str:
        """列出 modifier 滑条(名称/标签/当前值/取值范围)。

        group: 按组过滤(组名=mh_list_modifier_groups 里的名字,是 fullName 首段);
        search: 名称或标签的不区分大小写子串,如 search="age" 或 search="下巴";
        limit: 最多返回条数(默认 200)。
        """
        params = {'limit': max(1, min(int(limit), 3000))}
        if group:
            params['group'] = group
        if search:
            params['search'] = search
        return _fmt(client.request('list_modifiers', params,
                                   timeout=TIMEOUTS['list_modifiers']))

    @mcp.tool()
    def mh_get_modifier(name: str) -> str:
        """查单个 modifier 详情(当前值/范围/标签/同组兄弟滑条名)。name 是 group/name 全名。"""
        return _fmt(client.request('get_modifier', {'name': name},
                                   timeout=TIMEOUTS['get_modifier']))

    @mcp.tool()
    def mh_set_modifiers(values: dict, apply: bool = True) -> str:
        """批量设置 modifier(捏脸/改人的主入口)。

        values: {"group/name": 值} 字典,值自动钳到该滑条的 min/max
        (双侧滑条 -1..1:负减小正增大;单侧 0..1;宏 0..1);
        apply: true=改完立即重算网格(批量只重算一次,推荐)。
        未知名称不中断,逐项在 errors 里回报。示例:
        {"macrodetails/Gender": 1.0, "head/head-age-decr|incr": -0.4, "nose/nose-wide-incr": 0.3}
        """
        data = client.request('set_modifiers', {'values': values, 'apply': bool(apply)},
                              timeout=TIMEOUTS['set_modifiers'])
        n_err = len(data.get('errors') or {})
        head = '已设置 %d 项(已重算网格)。' % data.get('changed', 0)
        if n_err:
            head += ' 其中 %d 项名称无效(见 errors),可用 mh_list_modifiers 查正确名称:' % n_err
            head += ', '.join(list((data.get('errors') or {}).keys())[:8])
        return head + '\n' + _fmt(data.get('results'))

    @mcp.tool()
    def mh_set_macro(gender: float = None, age: float = None, height: float = None,
                     weight: float = None, muscle: float = None,
                     ethnicity: dict = None) -> str:
        """设置宏观体型(0..1)。gender 0=女/1=男;age 0=1岁/0.5=25岁/1=90岁;
        ethnicity={"caucasian":0.3,"african":0.0,"asian":0.7}。一次重算网格。"""
        params = {}
        for k in ('gender', 'age', 'height', 'weight', 'muscle'):
            v = locals()[k]
            if v is not None:
                params[k] = float(v)
        if ethnicity:
            params['ethnicity'] = ethnicity
        if not params:
            return '没有给出任何参数。'
        return _fmt(client.request('set_macro', params, timeout=TIMEOUTS['set_macro']))

    @mcp.tool()
    def mh_reset_modifiers(group: str = None, names: list = None, all: bool = False) -> str:
        """重置 modifier 回默认值。给 group(重置一组)、names(重置若干)或 all=true(全部重置,慎用)。"""
        return _fmt(client.request('reset_modifiers',
                                   {'group': group, 'names': names, 'all': bool(all)},
                                   timeout=TIMEOUTS['reset_modifiers']))

    @mcp.tool()
    def mh_symmetry(direction: str = 'left') -> str:
        """把当前脸部/体型修饰从一侧镜像到另一侧。direction: left(右→左对称)| right。"""
        return _fmt(client.request('symmetry', {'direction': direction},
                                   timeout=TIMEOUTS['symmetry']))

    # ------------------------------------------------------------------ 相机

    @mcp.tool()
    def mh_camera(preset: str = None, inclination: float = None, rotation: float = None,
                  zoom: float = None, position: list = None) -> str:
        """控制取景相机。preset 一选一: front/back/left/right/top/bottom(正交机位)、
        face(脸部特写)、reset 或 full-body(归位)。可再叠加 zoom/inclination/rotation/
        position 微调,如 preset=face + zoom=10 拉更近。返回最终相机参数。"""
        params = {}
        if preset:
            params['preset'] = preset
        if inclination is not None:
            params['inclination'] = float(inclination)
        if rotation is not None:
            params['rotation'] = float(rotation)
        if zoom is not None:
            params['zoom'] = float(zoom)
        if position is not None:
            params['position'] = position
        op = 'camera_preset' if preset else 'set_camera'
        return _fmt(client.request(op, params, timeout=TIMEOUTS[op]))

    @mcp.tool()
    def mh_get_camera() -> str:
        """读当前相机(inclination/rotation 度、zoom、position)。"""
        return _fmt(client.request('get_camera', timeout=TIMEOUTS['get_camera']))

    # ------------------------------------------------------------------ 截图

    @mcp.tool()
    def mh_screenshot(max_width: int = 1280, square: bool = False,
                      save_path: str = None) -> list:
        """截取当前 3D 视口并作为图片返回给 AI 直接查看(视觉闭环主力工具)。

        max_width: 降采样到该宽度(默认 1280,省 token);
        square: true=取中心正方形(人像特写构图);
        save_path: 自定义落盘路径(默认 用户目录\\exports\\ai_mcp\\latest.png)。
        窗口最小化时会报错——需保持 MakeHuman 窗口可见。
        """
        params = {'max_width': int(max_width), 'square': bool(square)}
        if save_path:
            params['path'] = save_path
        data = client.request('screenshot', params, timeout=TIMEOUTS['screenshot'])
        png = base64.b64decode(data['image_b64'])
        note = '截图 %dx%d,已存盘: %s' % (data['width'], data['height'], data['path'])
        return [Image(data=png, format='png'), note]

    # ------------------------------------------------------------------ 资产

    @mcp.tool()
    def mh_list_assets(type: str) -> str:
        """列举可用资产(%s)。返回 name/path 列表与当前穿戴项。""" % ASSET_TYPES
        return _fmt(client.request('list_assets', {'type': type},
                                   timeout=TIMEOUTS['list_assets']))

    @mcp.tool()
    def mh_wear_asset(type: str, name: str = None, path: str = None) -> str:
        """穿戴资产(%s)。name 支持完整名或唯一子串(如 name="bob" 匹配 bob 短发);
        path 也可给完整路径。skin 换肤(.mhmat);pose 摆姿势(.mhp/.bvh);
        clothes 可多次调用叠加多件。走 MakeHuman 正规穿戴通道,自动适配体型。""" % ASSET_TYPES
        params = {'type': type, 'path': path, 'name': name}
        return _fmt(client.request('wear_asset', params, timeout=TIMEOUTS['wear_asset']))

    @mcp.tool()
    def mh_remove_asset(type: str, name: str = None, all: bool = False) -> str:
        """脱下资产(%s)。单 slot 类型(发型等)直接脱;clothes 用 all=true 全脱,
        或 name 指定单件;pose 还原站姿。""" % ASSET_TYPES
        params = {'type': type, 'name': name, 'all': bool(all)}
        return _fmt(client.request('remove_asset', params,
                                   timeout=TIMEOUTS['remove_asset']))

    @mcp.tool()
    def mh_get_outfit() -> str:
        """读当前全套装扮(发型/眼/眉/睫/牙/舌/服装列表/皮肤/姿势)。"""
        return _fmt(client.request('get_outfit', timeout=TIMEOUTS['get_outfit']))

    # ------------------------------------------------------------------ 模型存取

    @mcp.tool()
    def mh_save_model(name: str) -> str:
        """把当前人形存为 .mhm(含全部 modifier/装扮/相机参数)。name 不带扩展名,
        存到 MakeHuman 模型目录(用户数据目录\\models\\<name>.mhm)。"""
        return _fmt(client.request('save_model', {'name': name},
                                   timeout=TIMEOUTS['save_model']))

    @mcp.tool()
    def mh_load_model(name: str = None, path: str = None) -> str:
        """加载 .mhm(恢复全部 modifier/装扮,含当时相机)。name 按模型目录里的文件名。"""
        return _fmt(client.request('load_model', {'name': name, 'path': path},
                                   timeout=TIMEOUTS['load_model']))

    @mcp.tool()
    def mh_list_models() -> str:
        """列出模型目录里全部 .mhm。"""
        return _fmt(client.request('list_models', timeout=TIMEOUTS['list_models']))

    # ------------------------------------------------------------------ 导出

    @mcp.tool()
    def mh_export(format: str = 'glb', name: str = 'model',
                  nc: bool = False, c: bool = True,
                  out_dir: str = None) -> str:
        """导出当前人形。

        format=glb: FBX→Blender 无头转 GLB(约 30-60 秒/个,需要 Blender;converter 随插件自带)。
          默认输出 <glb_out_root>\\<name>\\<tag>\\<tag>.glb,glb_out_root 默认是
          <MakeHuman 用户数据目录>\\exports\\ai_mcp(可在 ai_mcp.cfg 改);
          nc=true 额外导一份白膜(自动卸发脱衣、导完穿回)到 ...\\<name>\\nc\\nc.glb
          (动画/绑骨用),c=true 导带装束的一份;
        format=fbx: 直接编程导出 FBX(binary/cm/脚落地),默认落 MakeHuman exports 目录;
        format=obj: 快速 OBJ,默认落 MakeHuman exports 目录;
        out_dir: 覆盖输出目录(fbx/obj/glb 都生效)。
        """
        params = {'format': format, 'name': name, 'nc': bool(nc), 'c': bool(c)}
        if out_dir:
            params['out_dir'] = out_dir
        data = client.request('export_model', params, timeout=TIMEOUTS['export_model'])
        head = '导出完成:' if data.get('format') != 'glb' \
            else 'GLB 管线完成(FBX→Blender 转换):'
        return head + '\n' + _fmt(data.get('files'))

    # ------------------------------------------------------------------ 插件

    @mcp.tool()
    def mh_list_plugins() -> str:
        """列出 MakeHuman 已加载插件名(如 9_export_fbx / 7_targets)。"""
        return _fmt(client.request('list_plugins', timeout=TIMEOUTS['list_plugins']))

    @mcp.tool()
    def mh_load_plugin(name: str) -> str:
        """动态加载一个未启用的插件(如被 settings.ini excludePlugins 排除的
        7_targets/7_scripting)。name 是插件名;不提供卸载(需重启 MakeHuman)。"""
        return _fmt(client.request('load_plugin', {'name': name},
                                   timeout=TIMEOUTS['load_plugin']))

    # ------------------------------------------------------------------ 逃生舱

    @mcp.tool()
    def mh_run_python(code: str, redraw: bool = True) -> str:
        """在 MakeHuman 主线程执行任意 Python(逃生舱,任意插件 API 都能调)。

        预注入变量: G(app 全局)、app=G.app、human=selectedHuman、mh、gui3d、
        os/json/importlib/getpath。单表达式返回其值;语句块用分号或换行。
        返回 result/stdout/stderr(出错时附 traceback)。redraw=false 跳过重绘。
        """
        data = client.request('run_python', {'code': code, 'redraw': bool(redraw)},
                              timeout=TIMEOUTS['run_python'])
        head = ''
        if data.get('error'):
            head = '代码执行出错: %s\n' % data['error']
        return head + _fmt({k: data.get(k) for k in ('result', 'stdout', 'stderr')})

    return mcp
