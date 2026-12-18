import unreal, os
OUT = r"C:\Progetti\NoraMH\export_web"
os.makedirs(OUT, exist_ok=True)
base = "/Game/Metahuman/NoraMH"
reg = unreal.AssetRegistryHelpers.get_asset_registry()
log = []
want_tex = ["T_Body_BC_VT", "T_Head_LOD3_BC_VT", "T_EyeIrisL_BC", "T_EyeIrisR_BC", "T_EyeScleraL_BC",
            "T_Teeth_BC", "Hair_L_Straight_CardsAtlas_Attribute", "T_Body_N_VT", "T_Head_LOD3_N_VT"]
want_mesh = ["Hair_L_Straight_CardsMesh_Group0_LOD1", "Hair_L_Straight_CardsMesh_Group1_LOD1",
             "Eyebrows_M_SlightArch_CardsMesh_Group0_LOD1"]
for a in reg.get_assets_by_path(base, recursive=True):
    name = str(a.asset_name)
    cls = str(a.asset_class_path.asset_name)
    if name in want_tex or name in want_mesh:
        obj = unreal.load_asset(str(a.package_name))
        ext = ".png" if name in want_tex else ".fbx"
        for e in ([ext, ".tga"] if ext == ".png" else [ext]):
            t = unreal.AssetExportTask()
            t.object = obj
            t.filename = os.path.join(OUT, name + e)
            t.automated = True
            t.prompt = False
            t.replace_identical = True
            if e == ".fbx":
                o = unreal.FbxExportOption()
                o.collision = False
                o.level_of_detail = False
                t.options = o
            ok = unreal.Exporter.run_asset_export_task(t)
            log.append(f"{cls}\t{name}{e}\t{ok}")
            if ok:
                break
# parametri dei materiali capelli/pelle per i colori
for mi in ["MI_WI_Hair_L_Straight_Hair_Cards", "MI_Face_Skin_Baked_LOD3_VT", "MI_EyeL_Baked"]:
    for a in reg.get_assets_by_path(base, recursive=True):
        if str(a.asset_name) == mi:
            m = unreal.load_asset(str(a.package_name))
            try:
                for p in m.get_editor_property("vector_parameter_values"):
                    log.append(f"VEC {mi} {p.parameter_info.name} {p.parameter_value}")
                for p in m.get_editor_property("scalar_parameter_values"):
                    log.append(f"SCA {mi} {p.parameter_info.name} {p.parameter_value}")
            except Exception as ex:
                log.append(f"ERR {mi} {ex}")
open(os.path.join(OUT, "log.txt"), "w").write("\n".join(log))
unreal.log("ESPORTA FATTO")
