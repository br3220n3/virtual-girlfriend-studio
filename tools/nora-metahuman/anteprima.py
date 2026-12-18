import bpy, os, math
from mathutils import Vector
D = r"C:\Progetti\NoraMH\export_web"
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = 800, 1000
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.35, 0.38, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.8
for name, loc, en in [("key", (1.5, -3, 2.5), 600), ("fill", (-2, -2, 1.8), 250)]:
    l = bpy.data.lights.new(name, "AREA"); l.energy = en; l.size = 2
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector((0, 0, 1.4)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
cam = bpy.data.cameras.new("cam"); co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co); sc.camera = co
def shot(loc, target, lens, out):
    co.location = loc; cam.lens = lens
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(D, out); bpy.ops.render.render(write_still=True)
shot((0, -4.2, 1.0), (0, 0, 0.9), 50, "prev_corpo.png")
shot((0, -0.9, 1.62), (0, 0, 1.6), 60, "prev_viso.png")
shot((0.7, -0.6, 1.62), (0, 0, 1.6), 60, "prev_viso34.png")
