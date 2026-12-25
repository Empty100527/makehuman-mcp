# MakeHuman FBX → 编辑器 GLB(剥骨架/站立/落地/居中/贴图内嵌)
# 用法: blender --background --python plugin/9_ai_mcp/fbx2glb_makehuman.py -- <in.fbx> <out.glb>
# (随插件 9_ai_mcp 一起部署,由插件 GLB 导出流程自动调用;仅在 Blender 内运行,不依赖 MakeHuman 的 Python)
# 坑(2026-11-14):
#  1) Blender5.2 glTF 导出器自己做 (x,z,-y) Z-up→Y-up 转换——Blender 里保持 Z 朝上
#  2) 节点残留 translation 会被 GLTFLoader 叠加 → 导出时节点 transform 必须单位阵
#  3) 导出单位可能是厘米 → 按身高 0.3~3m 区间整体 ÷10 归一化
import bpy, os, sys
from mathutils import Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
src, dst = argv[0], argv[1]

def bbox(meshes):
    mins = [min((v.co[i] for o in meshes for v in o.data.vertices)) for i in range(3)]
    maxs = [max((v.co[i] for o in meshes for v in o.data.vertices)) for i in range(3)]
    return mins, maxs

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=src)
# 先删骨架再读矩阵(骨架的 0.1 缩放不该烘进网格)
for ob in list(bpy.data.objects):
    if ob.type == 'ARMATURE':
        bpy.data.objects.remove(ob, do_unlink=True)
# 脱父级(若有):保世界变换
bpy.context.view_layer.update()
for ob in list(bpy.data.objects):
    if ob.type == 'MESH' and ob.parent:
        mat = ob.matrix_world.copy(); ob.parent = None; ob.matrix_world = mat
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
bpy.context.view_layer.update()
# 本地矩阵烘进顶点,节点归零
for ob in meshes:
    ob.data.transform(ob.matrix_world)
    ob.matrix_world = Matrix.Identity(4)
m, M = bbox(meshes)
print("STEP1 baked bbox:", [round(v,2) for v in m], [round(v,2) for v in M])

# 站立:身高对齐 Z(绕全局 Y 转)
R_y = Matrix.Rotation(-1.5707964, 4, 'Y')   # X→Z(横躺沿X时)
R_x = Matrix.Rotation(1.5707964, 4, 'X')    # Y→Z 且脚留0(FBX 竖躺时脚在 y≈0,-90° 会头脚倒置)
for _ in range(4):
    m, M = bbox(meshes)
    dx, dy, dz = M[0]-m[0], M[1]-m[1], M[2]-m[2]
    if dz >= dx and dz >= dy: break
    rot = R_x if dy >= dx else R_y
    for o in meshes: o.data.transform(rot)
m, M = bbox(meshes)
print("STEP2 stood bbox:", [round(v,2) for v in m], [round(v,2) for v in M])

# 单位归一化:身高进 0.3~3m 区间(厘米/分米导出 ÷10)
while not (0.3 < M[2]-m[2] < 3):
    for o in meshes: o.data.transform(Matrix.Scale(0.1, 4))
    m, M = bbox(meshes)
print("STEP3 scaled height:", round(M[2]-m[2], 3))

# 居中 XZ + 脚落地 Z
off = [-(m[0]+M[0])/2, -(m[1]+M[1])/2, -m[2]]
for o in meshes:
    for v in o.data.vertices:
        v.co.x += off[0]; v.co.y += off[1]; v.co.z += off[2]
print("CONVERTED:", len(meshes), "meshes, height", round(M[2]-m[2],3), "->", dst)

bpy.ops.object.select_all(action='DESELECT')
bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', export_materials='EXPORT', export_image_format='AUTO')
print("GLB:", os.path.getsize(dst), "bytes")
