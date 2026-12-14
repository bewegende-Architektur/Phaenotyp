import bpy, time
from . import basics, material, progress


# handle lists in panel
# based on code by sinestesia and support by Gorgious
# check out this pages for explanation:
# https://sinestesia.co/blog/tutorials/using-uilists-in-blender/
# https://blenderartists.org/t/create-and-handle-multiple-uilists
def draw_list(scene, layout, phaenotyp_lists, current_index):
	row = layout.row()
	col = row.column(align=True)

	# draw list
	col.template_list("PHAENOTYP_UL_List", "", scene, phaenotyp_lists, scene, current_index)
	
	# new column
	col = row.column(align=True)
	
	# create items
	new = col.operator('phaenotyp_lists.new_item', icon='ADD', text="")
	delete = col.operator('phaenotyp_lists.delete_item', icon='REMOVE', text="")
	up = col.operator('phaenotyp_lists.move_item', icon='TRIA_UP', text="")
	up.direction = "UP"
	down = col.operator('phaenotyp_lists.move_item', icon='TRIA_DOWN', text="")
	down.direction = "DOWN"
	
	# pass arguments
	for op in [new, delete, up, down]:
		op.phaenotyp_lists = phaenotyp_lists
		op.current_index = current_index
	
	# update attribute
	if getattr(bpy.context.scene, current_index) >= 0 and getattr(bpy.context.scene, phaenotyp_lists):
		item = getattr(bpy.context.scene, phaenotyp_lists)[getattr(bpy.context.scene, current_index)]
		col.prop(item, "item_name", text="")
		col.prop(item, "item_value", text="")

def pre(layout):
	'''
	Panel for creating and preparing structure.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	# convert
	box_convert = layout.box()
	box_convert.label(text="Convert:")
	box_convert.operator("wm.curve_to_mesh_straight", text="Curves to mesh straight")
	box_convert.operator("wm.curve_to_mesh_curved", text="Curves to mesh curved")
	box_convert.operator("wm.meta_to_mesh", text="Meta to mesh")
	
	# from hull
	box_fh = layout.box()
	box_fh.label(text="From hull:")
	box_fh.prop(phaenotyp, "fh_input_type", text="")
	fh_input_type = phaenotyp.fh_input_type
	
	if fh_input_type == "even":
		# width, depth and height of structre
		box_fh.prop(phaenotyp, "fh_w", text="Width")
		box_fh.prop(phaenotyp, "fh_d", text="Depth")
		box_fh.prop(phaenotyp, "fh_h", text="Height")
	
	if fh_input_type == "individual":
		# based on code by sinestesia and support by Gorgious
		# check out this pages for explanation:
		# https://sinestesia.co/blog/tutorials/using-uilists-in-blender/
		# https://blenderartists.org/t/create-and-handle-multiple-uilists-pass-argument/1508288/7
		
		#box_fh = layout.row()
		box_fh.label(text="Width:")
		draw_list(scene, box_fh, "phaenotyp_fh_w", "phaenotyp_fh_w_index")

		#box_fh = layout.row()
		box_fh.label(text="Depth:")
		draw_list(scene, box_fh, "phaenotyp_fh_d", "phaenotyp_fh_d_index")
		
		#box_fh = layout.row()
		box_fh.label(text="Height:")
		draw_list(scene, box_fh, "phaenotyp_fh_h", "phaenotyp_fh_h_index")
	
	if fh_input_type != "-":
		box_fh.prop(phaenotyp, "fh_methode", text="")
		fh_methode = phaenotyp.fh_methode
		if fh_methode != "-":
			# offset
			if fh_methode == "grid":
				box_fh.prop(phaenotyp, "fh_o_x", text="Offset x")
				box_fh.prop(phaenotyp, "fh_o_y", text="Offset y")
				box_fh.prop(phaenotyp, "fh_o_z", text="Offset z")
				box_fh.prop(phaenotyp, "fh_rot", text="Rotation")
				
				# get hull form user
				hull = scene.get("<Phaenotyp>fh_hull")
				if not hull:
					box_fh.label(text="Hull:")
					box_fh.operator("wm.set_hull", text="Set")
				else:
					text = hull.name_full + " set as hull"
					box_fh.label(text=text)
					
					box_fh.operator("wm.from_hull", text="Create | Recreate")
			
			if fh_methode == "path":
				box_fh.prop(phaenotyp, "fh_amount", text="Amount")
				box_fh.prop(phaenotyp, "fh_o_c", text="Offset")
				
				# get hull form user
				hull = scene.get("<Phaenotyp>fh_hull")
				if not hull:
					box_fh.label(text="Hull:")
					box_fh.operator("wm.set_hull", text="Set")
				else:
					text = hull.name_full + " set as hull"
					box_fh.label(text=text)
					
					# get path form user
					path = scene.get("<Phaenotyp>fh_path")
					if not path:
						box_fh.label(text="Path:")
						box_fh.operator("wm.set_path", text="Set")
					else:
						text = path.name_full + " set as path"
						box_fh.label(text=text)
						
						box_fh.operator("wm.from_hull", text="Create | Recreate")
						
		# area
		area = scene.get("<Phaenotyp>fh_area")
		if area:
			text = "Area: " + str(round(area,2)) + " m²"
			box_fh.label(text=text)
		
	# refine
	box_refine = layout.box()
	box_refine.label(text="Refine:")
	box_refine.operator("wm.mesh_to_quads_simple", text="Mesh to quads simple")
	box_refine.operator("wm.mesh_to_quads_complex", text="Mesh to quads complex")
	box_refine.operator("wm.automerge", text="Automerge")
	box_refine.operator("wm.union", text="Union")
	box_refine.operator("wm.simplify_edges", text="Simplify edges")
	
	# gray out, if a structure is set allready
	if data:
		structure = data.get("structure")
		if structure:
			box_convert.enabled = False
			box_fh.enabled = False
			box_refine.enabled = False
		
def structure(layout):
	'''
	Panel for structure.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	# create box
	box_structure = layout.box()

	# check if phaenotyp created data allready
	state_temp = True

	if not data:
		state_temp = False

	else:
		structure = data.get("structure")

		# is the obj state? Maybe someone deleted the structure after calc ...
		if not structure:
			state_temp = False

		else:
			# Phaenotyp started, but no structure state by user
			if structure == None:
				state_temp = False

	# user needs to define a structure
	if not state_temp:
		box_structure.label(text="Structure:")
		box_structure.operator("wm.set_structure", text="Set")

	# user state a structure
	else:
		obj = data["structure"]
		box_structure.label(text = obj.name_full + " is state as structure.")

		data["panel_state"]["structure"] = True
		data["panel_grayed"]["structure"] = True

		# disable box
		box_structure.enabled = False

def scipy(layout):
	'''
	Panel for scipy.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")
	
	if data:
		if data["panel_state"]["structure"]:
			# check or uncheck scipy if available
			if data["scipy_available"]:
				box_scipy = layout.box()
				box_scipy.label(text = "Sparse matrix:")
				box_scipy.prop(phaenotyp, "use_scipy", text="Use scipy")

				# disable box
				if data["panel_grayed"]["scipy"]:
					box_scipy.enabled = False

def calculation_type(layout):
	'''
	Panel for calculation type.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	if data:
		if data["panel_state"]["structure"]:
			box_calculation_type = layout.box()
			box_calculation_type.label(text = "Calculation type:")
			box_calculation_type.prop(phaenotyp, "calculation_type", text="")

			calculation_type = phaenotyp.calculation_type
			type_of_joints = phaenotyp.type_of_joints
			
			if calculation_type == "geometrical":
				data["panel_state"]["calculation_type"] = True
				box_calculation_type.label(text="Geometry only. No FEA or sectional optimization.", icon='INFO')
				box_calculation_type.label(text="Supports and sections are optional.")
				return
			data["panel_state"]["calculation_type"] = False
			# for pynite
			if calculation_type == "first_order_linear":
				box_calculation_type.label(text="Linear analysis requires Full members.", icon='INFO')
			if calculation_type != "-":
				box_calculation_type.prop(phaenotyp, "type_of_joints", text="")
			
				# gray out panel if defined
				if type_of_joints != "-":
					data["panel_state"]["calculation_type"] = True
					data["panel_grayed"]["calculation_type"] = True
					blocked = calculation_type == "first_order_linear" and any(
						m["member_type"] != "full" for m in data["members"].values())
					box_calculation_type.enabled = blocked
					if blocked:
						box_calculation_type.label(text="Change solver to keep one-way members.", icon='ERROR')


def supports(layout):
	'''
	Panel for supports.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")
	

	if data:
		if data["panel_state"]["structure"] and data["panel_state"]["calculation_type"]:
			# define support
			box_supports = layout.box()
			box_supports.label(text="Support:")

			if phaenotyp.calculation_type == "geometrical":
				box_supports.prop(phaenotyp, "loc_x", text="Fix selected points")
			else:
				# show all types if pynite is used
				col = box_supports.column()
				split = col.split()
				split.prop(phaenotyp, "loc_x", text="loc x")
				split.prop(phaenotyp, "rot_x", text="rot x")

				col = box_supports.column()
				split = col.split()
				split.prop(phaenotyp, "loc_y", text="loc y")
				split.prop(phaenotyp, "rot_y", text="rot y")

				col = box_supports.column()
				split = col.split()
				split.prop(phaenotyp, "loc_z", text="loc z")
				split.prop(phaenotyp, "rot_z", text="rot z")

			box_supports.operator("wm.set_support", text="Set")

			state = data["panel_state"]
			state["supports"] = bool(data["supports"]) and not state.get("supports_pending")
			if data["supports"]:
				box_supports.label(text=f'{len(data["supports"])} fixed points')
			if phaenotyp.calculation_type != "geometrical" and not state["supports"]:
				for field in ("members", "quads", "file"):
					state[field] = False
				box_supports.label(text="Set supports to continue.", icon='INFO')
				if data["supports"]:
					box_supports.operator("wm.confirm_supports")

			# disable box
			if data["panel_grayed"]["supports"]:
				box_supports.enabled = False

def members(layout):
	'''
	Panel for members.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")
	

	if data:
		if data["panel_state"]["supports"] or phaenotyp.calculation_type == "geometrical":
			# define material and geometry
			box_members = layout.box()
			box_members.label(text="Members:")
			
			box_members.prop(phaenotyp, "profile_type", text="Shape:")
			profile_type = phaenotyp.profile_type

			if profile_type == "round_hollow":
				box_members.prop(phaenotyp, "height", text="Diameter")
				box_members.prop(phaenotyp, "wall_thickness", text="Wallthickness")

			if profile_type == "round_solid":
				box_members.prop(phaenotyp, "height", text="Diameter")

			if profile_type == "rect_hollow":
				box_members.prop(phaenotyp, "height", text="Height")
				box_members.prop(phaenotyp, "width", text="Width")
				box_members.prop(phaenotyp, "wall_thickness", text="Wallthickness")

			if profile_type == "rect_solid":
				box_members.prop(phaenotyp, "height", text="Height")
				box_members.prop(phaenotyp, "width", text="Width")

			if profile_type == "standard_profile":
				box_members.prop(phaenotyp, "profiles", text="Profile")

			if profile_type == "large_steel_hollow":
				box_members.prop(phaenotyp, "height", text="Height")
				box_members.prop(phaenotyp, "width", text="Width")
				box_members.prop(phaenotyp, "wall_thickness", text="Wallthickness")
				if phaenotyp.calculation_type != "geometrical":
					limits = box_members.column(align=True)
					limits.label(text="Optimization limits (cm)", icon='INFO')
					limits.label(text=f"Height {material.LSH_MIN_HEIGHT:g}–{material.MAX_SECTION_SIZE:g}, width {material.LSH_MIN_WIDTH:g}–{material.MAX_SECTION_SIZE:g}")
					limits.label(text=f"Minimum wall thickness {material.LSH_MIN_WALL:g}")

			geometrical = phaenotyp.calculation_type == "geometrical"
			if not geometrical:
				# Zug, Druck, Beides, Knicken
				if phaenotyp.calculation_type == "first_order_linear":
					row = box_members.row()
					row.enabled = False
					row.label(text="Type: Full")
					box_members.label(text="Tension / compression only requires", icon='INFO')
					box_members.label(text="First order or Second order.")
				else:
					box_members.prop(phaenotyp, "member_type", text="Type")
				box_members.prop(phaenotyp, "buckling_resolution", text="Buckling resolution")

				# Ausrichtung und Winkel
				box_members.prop(phaenotyp, "member_orientation", text="Orientation")
				box_members.prop(phaenotyp, "member_angle", text="Angle")

			box_members.prop(phaenotyp, "material", text="Material")
			try:
				material.initialize_member(phaenotyp)
				error = None
			except ValueError as exc:
				error = str(exc)
			if geometrical:
				if phaenotyp.material == "custom":
					box_members.prop(phaenotyp, "rho", text="Density g/cm³")
			elif phaenotyp.material == "custom":
				box_members.prop(phaenotyp, "E", text="Modulus of elasticity kN/cm²")
				box_members.prop(phaenotyp, "G", text="Shear modulus kN/cm²")
				box_members.prop(phaenotyp, "rho", text="Density g/cm3")

				box_members.prop(phaenotyp, "acceptable_sigma", text="Acceptable sigma kN/cm²")
				box_members.prop(phaenotyp, "acceptable_shear", text="Acceptable shear kN/cm²")
				box_members.prop(phaenotyp, "acceptable_torsion", text="Acceptable torsion kN/cm²")
				box_members.prop(phaenotyp, "acceptable_sigmav", text="Acceptable sigmav kN/cm²")
				box_members.prop(phaenotyp, "kn_custom", text="kn")
				
			if error:
				box_members.label(text=error, icon='ERROR')
				return
			if not geometrical and phaenotyp.material != "custom":
				box_members.label(text="E = " + str(material.current["E"]) + " kN/cm²")

				box_members.label(text="G = " + str(material.current["G"]) + " kN/cm²")

				box_members.label(text="rho = " + str(material.current["rho"]) + " g/cm3")

				box_members.label(text="Acceptable sigma = " + str(material.current["acceptable_sigma"]) + " kN/cm²")

				box_members.label(text="Acceptable shear = " + str(material.current["acceptable_shear"]) + " kN/cm²")
				box_members.label(text="Acceptable torsion = " + str(material.current["acceptable_torsion"]) + " kN/cm²")
				box_members.label(text="Acceptable sigmav = " + str(material.current["acceptable_sigmav"]) + " kN/cm²")

			if not geometrical:
				box_members.label(text="Iy = " + str(round(material.current["Iy"], 4)) + " cm⁴")
				box_members.label(text="Iz = " + str(round(material.current["Iz"], 4)) + " cm⁴")

				box_members.label(text="J = " + str(round(material.current["J"], 4)) + " cm⁴")

			box_members.label(text="A = " + str(round(material.current["A"], 4)) + " cm²")
			box_members.label(text="Weight = " + str(round(material.current["weight_A"], 4)) + " kg/m")
			
			if not geometrical:
				box_members.prop(phaenotyp, "psf_members", text="Partial safety factor")
				
			box_members.operator("wm.set_member", text="Set")

			# display amount of defined edges
			amount = len(data["members"])
			if amount > 0:
				text = str(amount) + " edges set as members."
				box_members.label(text=text)
			
				data["panel_state"]["members"] = True

			# disable box
			if data["panel_grayed"]["members"]:
				box_members.enabled = False

def quads(layout):
	'''
	Panel for quads.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")
	

	if data:
		if data["panel_state"]["supports"] or phaenotyp.calculation_type == "geometrical":
			# define material and geometry
			box_quads = layout.box()
			box_quads.label(text="Quads:")
				
			box_quads.prop(phaenotyp, "thickness", text="Thickness")
				
			box_quads.prop(phaenotyp, "material_quads", text="")
				
			if phaenotyp.calculation_type == "geometrical":
				if phaenotyp.material_quads == "custom":
					box_quads.prop(phaenotyp, "rho_quads", text="Density g/cm³")
					rho = phaenotyp.rho_quads
				else:
					mat = next(m for m in material.library_quads if m[0] == phaenotyp.material_quads)
					rho = mat[5]
				mass = material.quad_mass_per_area(phaenotyp.thickness, rho)
				box_quads.label(text=f"Weight = {mass:.4g} kg/m²")
			else:
				if phaenotyp.material_quads == "custom":
					box_quads.prop(phaenotyp, "E_quads", text="Modulus of elasticity kN/cm²")
					box_quads.prop(phaenotyp, "G_quads", text="Modulus of elasticity kN/cm²")
					box_quads.prop(phaenotyp, "nu_quads", text="Poisson's ratio")
					box_quads.prop(phaenotyp, "rho_quads", text="Density g/cm3")

					for key in ("acceptable_sigma", "acceptable_shear", "acceptable_sigmav", "kn_custom"):
						box_quads.prop(phaenotyp, key + "_quads")
					try:
						material.initialize_custom_quad(phaenotyp)
					except ValueError as exc:
						box_quads.label(text=str(exc), icon='ERROR')
						return

					box_quads.label(text="Weight = " + str(round(material.quad_mass_per_area(phaenotyp.thickness, phaenotyp.rho_quads), 4)) + " kg/m²")

				else:
					# pass input form library to data
					for mat in material.library_quads:
						if phaenotyp.material_quads == mat[0]: # select correct material
							# current setting passed from gui
							# (because a property can not be set in gui)

							E = mat[2]
							G = mat[3]
							nu = mat[4]
							rho = mat[5]

							acceptable_sigma = mat[6]
							acceptable_shear = mat[7]
							acceptable_sigmav = mat[8]
							knick_model = mat[9]

							material.current_quads["E"] = E
							material.current_quads["G"] = G
							material.current_quads["nu"] = nu
							material.current_quads["rho"] = rho

							material.current_quads["acceptable_sigma"] = acceptable_sigma
							material.current_quads["acceptable_shear"] = acceptable_shear
							material.current_quads["acceptable_sigmav"] = acceptable_sigmav
							material.current_quads["knick_model"] = knick_model

							box_quads.label(text="E = " + str(E) + " kN/cm²")
							box_quads.label(text="G = " + str(G) + " kN/cm²")
							box_quads.label(text="nu = " + str(nu))
							box_quads.label(text="rho = " + str(rho) + " g/cm³")

							box_quads.label(text="acceptable_sigma = " + str(acceptable_sigma) + " kN/cm²")
							box_quads.label(text="acceptable_shear = " + str(acceptable_shear) + " kN/cm²")
							box_quads.label(text="acceptable_sigmav = " + str(acceptable_sigmav) + " kN/cm²")
							box_quads.label(text="Buckling curve = " + str(knick_model))

					box_quads.label(text="Weight = " + str(round(material.quad_mass_per_area(phaenotyp.thickness, rho), 4)) + " kg/m²")

				box_quads.prop(phaenotyp, "psf_quads", text="Partial safety factor")
			box_quads.operator("wm.set_quad", text="Set")

			# display amount of defined faces
			amount = len(data["quads"])
			if amount > 0:
				text = str(amount) + " faces set as quads."
				box_quads.label(text=text)
				
				data["panel_state"]["quads"] = True

			# disable box
			if data["panel_grayed"]["quads"]:
				box_quads.enabled = False

def loads(layout):
	'''
	Panel for loads.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")
	

	if data:
		if data["panel_state"]["members"] or data["panel_state"]["quads"]:
			box_loads = layout.box()
			box_loads.label(text="Loads:")
			box_loads.prop(phaenotyp, "load_type", text="")

			if phaenotyp.load_type == "vertices":
				box_loads.prop(phaenotyp, "load_FX", text="Axial x")
				box_loads.prop(phaenotyp, "load_FY", text="Axial y")
				box_loads.prop(phaenotyp, "load_FZ", text="Axial z")
			
				box_loads.prop(phaenotyp, "load_MX", text="Moment x (kN·cm)")
				box_loads.prop(phaenotyp, "load_MY", text="Moment y (kN·cm)")
				box_loads.prop(phaenotyp, "load_MZ", text="Moment z (kN·cm)")
			
			if phaenotyp.load_type == "edges":
				box_loads.prop(phaenotyp, "load_FX", text="Axial x")
				box_loads.prop(phaenotyp, "load_FY", text="Axial y")
				box_loads.prop(phaenotyp, "load_FZ", text="Axial z")

				box_loads.prop(phaenotyp, "load_Fx", text="Axial x local")
				box_loads.prop(phaenotyp, "load_Fy", text="Axial y local")
				box_loads.prop(phaenotyp, "load_Fz", text="Axial z local")
					
			if phaenotyp.load_type == "faces":
				box_loads.prop(phaenotyp, "load_normal", text="Normal (Like wind)")
				box_loads.prop(phaenotyp, "load_projected", text="Projected (Like snow)")
				box_loads.prop(phaenotyp, "load_area_z", text="Area z (Like weight of facade)")
			
			box_loads.prop(phaenotyp, "psf_loads", text="Partial safety factor")
			
			box_loads.operator("wm.set_load", text="Set")

			len_loads = len(data["loads_v"]) + len(data["loads_e"]) + len(data["loads_f"])
			if len_loads > 0:
				text = str(len_loads) + " loads defined."
				box_loads.label(text=text)

			# disable box
			if data["panel_grayed"]["loads"]:
				box_loads.enabled = False

def file(layout):
	'''
	Panel for file.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	if data and phaenotyp.calculation_type != "geometrical":
		if data["panel_state"]["members"] or data["panel_state"]["quads"]:
			if not bpy.data.is_saved:
				box_file = layout.box()
				box_file.label(text="Please save Blender-File first.")

			else:
				data["panel_state"]["file"] = True

def mode(layout):
	'''
	Panel for mode.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	box_start = layout.box()
	box_start.label(text="Mode:")
	box_start.prop(phaenotyp, "mode", text="")
	if phaenotyp.calculation_type == "geometrical":
		box_start.label(text="Geometrical · no FEA", icon='INFO')
	if str(frame) in data["frames"] and not basics.frame_done(data, frame):
		box_start.label(text="Recalculate this frame before using results.", icon='INFO')

def transformation(layout):
	'''
	Panel for transformation.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	if not data or not basics.run_ready(scene):
		return
	box_assimilation = layout.box()
	box_assimilation.label(text="Assimilation:")
	box_assimilation.prop(phaenotyp, "assimilate_length", text="Length")
	box_assimilation.prop(phaenotyp, "assimilate_strength", text="Strength")
	box_assimilation.prop(phaenotyp, "assimilate_iterations", text="Iterations")
	box_assimilation.operator("wm.assimilate", text="Start")

	box_actuator = layout.box()
	box_actuator.label(text="Actuator:")
	box_actuator.prop(phaenotyp, "actuator_length", text="Length")
	box_actuator.prop(phaenotyp, "actuator_strength", text="Strength")
	box_actuator.prop(phaenotyp, "actuator_iterations", text="Iterations")
	box_actuator.operator("wm.actuator", text="Start")

	box_goal = layout.box()
	box_goal.label(text="Reach goal:")
	box_goal.prop(phaenotyp, "goal_strength", text="Strength")
	box_goal.prop(phaenotyp, "goal_iterations", text="Iterations")
	box_goal.operator("wm.reach_goal", text="Start")

	box_wool = layout.box()
	box_wool.label(text="Wool threads:")
	box_wool.prop(phaenotyp, "gravity_strength", text="Gravity strength")
	box_wool.prop(phaenotyp, "link_strength", text="Link strength")
	box_wool.prop(phaenotyp, "bonding_threshold", text="Bonding threshold")
	box_wool.prop(phaenotyp, "bonding_strength", text="Bonding strength")
	box_wool.prop(phaenotyp, "wool_iterations", text="Iterations")
	box_wool.operator("wm.wool_threads", text="Start")

	box_crown = layout.box()
	box_crown.label(text="Crown shyness:")
	box_crown.prop(phaenotyp, "shyness_threshold", text="Shyness threshold")
	box_crown.prop(phaenotyp, "shyness_strength", text="Shyness strength")
	box_crown.prop(phaenotyp, "growth_strength", text="Growth strength")
	box_crown.prop(phaenotyp, "crown_iterations", text="Iterations")
	box_crown.operator("wm.crown_shyness", text="Start")

	box_animation = layout.box()
	box_animation.label(text="Animation:")
	box_animation.prop(phaenotyp, "assimilate_update", text="Assimilate")
	box_animation.prop(phaenotyp, "actuator_update", text="Actuator")
	box_animation.prop(phaenotyp, "goal_update", text="Goal")
	box_animation.prop(phaenotyp, "wool_update", text="Wool threads")
	box_animation.prop(phaenotyp, "crown_update", text="Crown shyness")
	if bpy.context.screen.is_animation_playing:
		box_animation.operator("screen.animation_play", text="Stop")
	else:
		box_animation.operator("screen.animation_play", text="Start")

	box_state = layout.box()
	box_state.label(text="State:")
	stored = data["process"].get("stored")
	if stored:
		box_state.operator("wm.store_co", text="Overwrite")
		box_state.operator("wm.restore_co", text="Restore")
	else:
		box_state.operator("wm.store_co", text="Store")


def single_frame(layout):
	'''
	Panel for single frame.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	members = data.get("members")
	quads = data.get("quads")
		
	if not data or not basics.run_ready(scene):
		return
	# analysis
	if phaenotyp.calculation_type == "geometrical":
		layout.operator("wm.calculate_single_frame", text="Measure geometry")
		return
	box_analysis = layout.box()
	box_analysis.label(text="Analysis:")
	box_analysis.operator("wm.calculate_single_frame", text="Start")

	# Optimization
	box_opt = layout.box()
	box_opt.label(text="Optimization:")

	result = basics.frame_done(data, frame)
	if result:
		if members:
			box_opt.prop(phaenotyp, "optimization_pn", text="")
			box_opt.operator("wm.optimize_members", text="Optimize Members")
		if quads:
			box_opt.operator("wm.optimize_quads_approximate", text="Quads approximate")
			box_opt.operator("wm.optimize_quads_utilization", text="Quads utilization")
	else:
		box_opt.label(text="Run single analysis first.")

	# Topology
	box_top = layout.box()
	box_top.label(text="Topology:")

	if members:
		result = basics.frame_done(data, frame)
		if result:
			box_top.operator("wm.topolgy_decimate", text="Decimate")
			decimate_group = data["structure"].vertex_groups.get("<Phaenotyp>decimate")
			if decimate_group:
				structure = data.get("structure")
				mod = structure.modifiers["<Phaenotyp>decimate"]
				box_top.prop(mod, "ratio", text="Ratio")
				box_top.operator("wm.topolgy_decimate_apply", text="Apply | Restart")

		else:
			box_top.label(text="Run single analysis first.")
	else:
		box_top.label(text="Decimate topology only works with members.")

def animation(layout):
	'''
	Panel for animation.
	:param layout: Passed layout of phaenotyp panel.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	data = scene.get("<Phaenotyp>")
	if not data or not basics.run_ready(scene):
		return
	_draw_sections(layout, phaenotyp, data, animation=True)
	box_animation = layout.box()
	box_animation.label(text="Animation:")
	if (phaenotyp.calculation_type == "geometrical" and data["individuals"] and
			(phaenotyp.wool_update or phaenotyp.assimilate_update or phaenotyp.actuator_update
			 or phaenotyp.goal_update or phaenotyp.crown_update)):
		box_animation.label(text="Saved candidates control the shape.", icon='INFO')
		box_animation.label(text="Wool and other transformations are paused.")
	box_animation.operator("wm.calculate_animation", text="Start")

def _draw_sections(layout, p, data, animation=False):
	if p.calculation_type == "geometrical":
		return
	box = layout.box()
	box.label(text="Optimization:")
	if data["members"]:
		box.prop(p, "optimization_pn", text="")
	if data["quads"]:
		box.prop(p, "optimization_quads", text="")
	if basics.optimization_enabled(bpy.context.scene):
		if animation:
			box.prop(p, "animation_optimization_type", text="")
		box.prop(p, "optimization_amount", text="Amount of sectional optimization")


def _draw_fitness(layout, p, data):
	_draw_sections(layout, p, data)
	box = layout.box()
	box.label(text="Fitness function:")
	available = basics.fitness_fields(p, data)
	for field, label in (
			("volume", "Volume"), ("area", "Area"), ("weight", "Weight"),
			("rise", "Rise"), ("span", "Span"), ("cantilever", "Cantilever"),
			("length", "Member length" if data["members"] else "Edge length"),
			("deflection_members", "Deflection members"), ("deflection_quads", "Deflection quads"),
			("average_sigma_members", "Sigma members"), ("average_sigmav_quads", "Sigmav quads"),
			("average_strain_energy", "Strain energy (members only)")):
		if p.calculation_type == "geometrical" and field not in basics.GEOMETRY_FIELDS:
			continue
		if field == "length" and field not in available:
			continue
		row = box.row()
		row.enabled = field in available
		name = "fitness_" + field
		if hasattr(p, name + "_invert"):
			row = row.split()
			row.prop(p, name, text=label)
			row.prop(p, name + "_invert", text="Invert")
		else:
			row.prop(p, name, text=label)
	if not basics.fitness_weights(p, data):
		box.label(text="Choose an available fitness criterion.", icon='ERROR')


def bruteforce(layout):
	'''
	Panel for bruteforce.
	:param layout: Passed layout of phaenotyp panel.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	data = scene.get("<Phaenotyp>")
	if not data or not basics.run_ready(scene):
		return
	shape_key = data["structure"].data.shape_keys
	if not shape_key or len(shape_key.key_blocks) < 2:
		box_bf = layout.box()
		box_bf.label(text="Bruteforce:")
		box_bf.label(text="Please set shape keys first.")
	else:
		_draw_fitness(layout, phaenotyp, data)

		box_shape_keys = layout.box()
		box_shape_keys.label(text="Shape keys:")
		for keyblock in shape_key.key_blocks:
			name = keyblock.name
			box_shape_keys.label(text=name)

		# check generation_size and elitism
		box_start = layout.box()
		box_start.label(text="Bruteforce:")
		box_start.operator("wm.bf_start", text="Start")

		if basics.fitness_ready(data) and not bpy.context.screen.is_animation_playing:
			box_select = layout.box()
			box_select.label(text="Select individual by fitness:")
			box_select.prop(phaenotyp, "ranking", text="Result sorted by fitness.")
			if phaenotyp.ranking >= len(data["individuals"]):
				text = "Only " + str(len(data["individuals"])) + " available."
				box_select.label(text=text)
			else:
				# show
				box_select.operator("wm.ranking", text="Generate")

			box_rendering = layout.box()
			box_rendering.label(text="Render sorted indiviuals:")
			box_rendering.operator("wm.render_animation", text="Generate")

def genetic_algorithm(layout):
	'''
	Panel for genetic algorithm.
	:param layout: Passed layout of phaenotyp panel.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	data = scene.get("<Phaenotyp>")
	if not data or not basics.run_ready(scene):
		return
	shape_key = data["structure"].data.shape_keys
	if not shape_key or len(shape_key.key_blocks) < 2:
		box_ga = layout.box()
		box_ga.label(text="Genetic algorithm:")
		box_ga.label(text="Please set shape keys first.")
	else:
		# Genetic Mutation:
		box_ga = layout.box()
		box_ga.label(text="Mutation:")
		box_ga.prop(phaenotyp, "mate_type", text="Type of mating")
		box_ga.prop(phaenotyp, "generation_size", text="Size of generation for GA")
		box_ga.prop(phaenotyp, "elitism", text="Size of elitism for GA")
		box_ga.prop(phaenotyp, "generation_amount", text="Amount of generations")

		_draw_fitness(layout, phaenotyp, data)

		box_shape_keys = layout.box()
		box_shape_keys.label(text="Shape keys:")
		for keyblock in shape_key.key_blocks:
			name = keyblock.name
			box_shape_keys.label(text=name)

		# check generation_size and elitism
		box_start = layout.box()
		box_start.label(text="Genetic algorithm:")
		if phaenotyp.generation_size*0.5 > phaenotyp.elitism:
			box_start.operator("wm.ga_start", text="Start")
		else:
			box_start.label(text="Elitism should be smaller than 50% of generation size.")

		if basics.fitness_ready(data) and not bpy.context.screen.is_animation_playing:
			box_select = layout.box()
			box_select.label(text="Select individual by fitness:")
			box_select.prop(phaenotyp, "ranking", text="Result sorted by fitness.")
			if phaenotyp.ranking >= len(data["individuals"]):
				text = "Only " + str(len(data["individuals"])) + " available."
				box_select.label(text=text)
			else:
				# show
				box_select.operator("wm.ranking", text="Generate")

			box_rendering = layout.box()
			box_rendering.label(text="Render sorted indiviuals:")
			box_rendering.operator("wm.render_animation", text="Generate")

def bayesian_modeling(layout):
	'''
	Panel for bayesian modeling.
	:param layout: Passed layout of phaenotyp panel.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	data = scene.get("<Phaenotyp>")
	if not data or not basics.run_ready(scene):
		return
	shape_key = data["structure"].data.shape_keys
	if not shape_key or len(shape_key.key_blocks) < 2:
		box_bm = layout.box()
		box_bm.label(text="Bayesian modeling:")
		box_bm.label(text="Please set shape keys first.")
	else:
		# Bayesian modelling:
		box_bm = layout.box()
		box_bm.label(text="Setup:")
		box_bm.prop(phaenotyp, "bm_iterations", text="Iterations")
		box_bm.prop(phaenotyp, "bm_acq", text="")
		box_bm.prop(phaenotyp, "bm_factor", text="")

		_draw_fitness(layout, phaenotyp, data)

		box_shape_keys = layout.box()
		box_shape_keys.label(text="Shape keys:")
		for keyblock in shape_key.key_blocks:
			name = keyblock.name
			box_shape_keys.label(text=name)

		# check generation_size and elitism
		box_start = layout.box()
		box_start.label(text="Bayesian modelling:")
		basics.check_external_libs()
		if not bpy.data.filepath:
			box_start.label(text="Save the Blender file to set the output directory.")
		elif basics.external_libs_loaded:
			box_start.operator("wm.bm_start", text="Start")
		else:
			box_start.label(text="Bayesian dependencies are missing", icon="ERROR")
			box_start.label(text="Reinstall the complete Extension ZIP")

		if basics.fitness_ready(data) and not bpy.context.screen.is_animation_playing:
			box_select = layout.box()
			box_select.label(text="Select individual by fitness:")
			box_select.prop(phaenotyp, "ranking", text="Result sorted by fitness.")
			if phaenotyp.ranking >= len(data["individuals"]):
				text = "Only " + str(len(data["individuals"])) + " available."
				box_select.label(text=text)
			else:
				# show
				box_select.operator("wm.ranking", text="Generate")

			box_rendering = layout.box()
			box_rendering.label(text="Render sorted indiviuals:")
			box_rendering.operator("wm.render_animation", text="Generate")

def show_progress(layout):
	'''
	Panel for progress.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	
	# reset data
	box_progress = layout.box()
	
	# show jobs and bar
	jobs_done = basics.jobs_total - len(basics.jobs)
	text = "Job " + str(jobs_done) + " of " + str(basics.jobs_total) + " done"
	box_progress.label(text=text)
	
	box_progress.prop(phaenotyp, "jobs_percentage", text="")
	
	# show time
	box_progress.alignment = 'RIGHT'

	time_started = time.strftime("%H:%M:%S", time.localtime(basics.time_started))
	text =  "started: " + str(time_started)
	box_progress.label(text=text)
	
	time_elapsed = time.strftime("%H:%M:%S", time.gmtime(basics.time_elapsed))
	text = "elapsed: " + str(time_elapsed)
	box_progress.label(text=text)
	
	time_left = time.strftime("%H:%M:%S", time.gmtime(basics.time_left))
	text = "Left: " + str(time_left)
	box_progress.label(text=text)
	
	# open web
	if progress.http.active == False:
		box_progress.operator("wm.run_web", text="Open webinterface")
	
	# cancle
	if basics.is_running_jobs == True:
		if progress.http.active == False:
			box_progress.operator("wm.stop_jobs", text="Cancle")
		else:
			if len(basics.jobs) > 0:
				box_progress.operator("wm.stop_jobs", text="Cancle | stop webinterface")
			else:
				box_progress.operator("wm.stop_jobs", text="Stop webinterface")
	
	# if webinterface is not running, panel will be closed automatically
	
def gradient_descent(layout):
	'''
	Panel for gradient descent.
	:param layout: Passed layout of phaenotyp panel.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	data = scene.get("<Phaenotyp>")
	if not data or not basics.run_ready(scene):
		return
	shape_key = data["structure"].data.shape_keys
	if not shape_key or len(shape_key.key_blocks) < 2:
		box_gd = layout.box()
		box_gd.label(text="Gradient descent:")
		box_gd.label(text="Please set shape keys first.")
	else:
		# Genetic Mutation:
		box_gd = layout.box()
		box_gd.label(text="Learing:")
		box_gd.prop(phaenotyp, "gd_delta", text="Delta")
		box_gd.prop(phaenotyp, "gd_learning_rate", text="Learning rate")
		box_gd.prop(phaenotyp, "gd_abort", text="Abort")
		box_gd.prop(phaenotyp, "gd_max_iteration", text="Max iteration")

		_draw_fitness(layout, phaenotyp, data)

		box_shape_keys = layout.box()
		box_shape_keys.label(text="Shape keys:")
		for keyblock in shape_key.key_blocks:
			name = keyblock.name
			box_shape_keys.label(text=name)

		box_gd_start = layout.box()
		box_gd_start.label(text="Genetic descent:")
		box_gd_start.operator("wm.gd_start", text="Start")

def visualization(layout):
	'''
	Panel for visualization.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	members = data.get("members")
	quads = data.get("quads")

	box_viz = layout.box()
	box_viz.label(text="Vizualisation:")

	### structure
	box_viz.prop(phaenotyp, "viz_show_structure", text="Structure")
	if phaenotyp.viz_show_structure == True:
		box_viz.label(text = "structure available.")

	### supports
	box_viz.prop(phaenotyp, "viz_show_supports", text="Supports")
	if phaenotyp.viz_show_supports == True:
		box_viz.label(text = str(len(data["supports"])) + " supports available.")

	### loads
	box_viz.prop(phaenotyp, "viz_show_loads", text="Loads")
	if phaenotyp.viz_show_loads == True:
		len_loads = len(data["loads_v"]) + len(data["loads_e"]) + len(data["loads_f"])
		box_viz.label(text = str(len_loads) + " loads available.")

	### members and quads
	if members:
		box_viz.prop(phaenotyp, "viz_show_members", text="Members")

	if members:
		if phaenotyp.viz_show_members == True:
			box_viz.prop(phaenotyp, "forces_pn", text="")
			box_viz.operator("wm.get_boundaries", text="Get boundaries")
			box_viz.prop(phaenotyp, "viz_boundaries_members", text="Boundaries members")

			box_viz.prop(phaenotyp, "viz_scale", text="Scale force", slider=True)
			box_viz.prop(phaenotyp, "viz_deflection_scale", text="Scale deformation")
			box_viz.prop(phaenotyp, "viz_deflection", text="Deflected / original", slider=True)

	if quads:
		if quads:
			box_viz.prop(phaenotyp, "viz_show_quads", text="Quads")
			if phaenotyp.viz_show_quads == True:
				box_viz.prop(phaenotyp, "forces_quads", text="")
				box_viz.operator("wm.get_boundaries", text="Get boundaries")
				box_viz.prop(phaenotyp, "viz_boundaries_quads", text="Boundaries quads")

				box_viz.prop(phaenotyp, "viz_scale", text="Scale force", slider=True)
				box_viz.prop(phaenotyp, "viz_deflection_scale", text="Scale deformation")
				box_viz.prop(phaenotyp, "viz_deflection", text="Deflected / original", slider=True)

	# stresslines
	if quads:
		box_viz.prop(phaenotyp, "viz_show_stresslines", text="Stresslines")
		if phaenotyp.viz_show_stresslines == True:
			box_viz.prop(phaenotyp, "viz_stressline_scale", text="Scale of stresslines", slider=True)
			box_viz.prop(phaenotyp, "viz_stressline_length", text="Scale of stresslines", slider=True)

def i_profiles(layout):
	'''
	Panel to change pipe to profile.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	members = data.get("members")
	if members:
		box_profiles = layout.box()
		box_profiles.label(text="Profiles:")
		box_profiles.prop(phaenotyp, "profiles", text="")
		
def text(layout):
	'''
	Panel for text.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	box_text = layout.box()
	box_text.label(text="Result:")
	critical = data["frames"][str(frame)].get("lsh_at_limit")
	if critical:
		warning = box_text.column(align=True)
		warning.alert = True
		warning.label(text=f"Overloaded at {material.MAX_SECTION_SIZE:g} cm", icon='ERROR')
		warning.label(text="Steel hollow members")
		for i in range(0, len(critical), 6):
			warning.label(text=", ".join(str(idx) for idx in critical[i:i+6]))
	result = data["frames"][str(frame)]
	for key, unit in (("volume", "m³"), ("area", "m²"), ("length", "m"), ("weight", "kg"),
					  ("rise", "m"), ("span", "m"), ("cantilever", "m")):
		if key in result:
			label = key.title()
			if key == "length" and result.get("geometrical"):
				label = "Member length" if data["members"] else "Edge length"
			box_text.label(text=f"{label}: {round(result[key], 3)} {unit}")

def info(layout):
	'''
	Panel for info.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")
	scene_id = data["scene_id"]

	box_info = layout.box()
	box_info.label(text="Info:")
	selected_objects = bpy.context.selected_objects
	if len(selected_objects) > 1:
		box_info.label(text="Please select one vizualisation object only - too many objects")

	elif len(selected_objects) == 0:
		box_info.label(text="Please select a vizualisation object - no object selected")

	elif selected_objects[0].name_full !=  "<Phaenotyp>members_" + str(scene_id) and selected_objects[0].name_full !=  "<Phaenotyp>quads_" + str(scene_id):
		box_info.label(text="Please select a vizualisation object - wrong object selected")

	else:
		if context.active_object.mode == 'EDIT':
			# selection for members
			if selected_objects[0].name_full ==  "<Phaenotyp>members_" + str(scene_id):
				vert_sel = bpy.context.active_object.data.total_vert_sel
				if vert_sel != 1:
					box_info.label(text="Select one vertex only")

				else:
					box_info.operator("wm.text", text="Generate")
					if len(data["texts"]) > 0:
						for text in data["texts"]:
							box_info.label(text=text)

			# seleciton for quads
			if selected_objects[0].name_full !=  "<Phaenotyp>members_" + str(scene_id):
				face_sel = bpy.context.active_object.data.total_face_sel
				if face_sel != 1:
					box_info.label(text="Select one face only")

				else:
					box_info.operator("wm.text", text="Generate")
					if len(data["texts"]) > 0:
						for text in data["texts"]:
							box_info.label(text=text)

		else:
			box_info.label(text="Switch to edit-mode")
			data["texts"] = []

def selection(layout):
	'''
	Panel for selection.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	box_selection = layout.box()
	box_selection.label(text="Selection:")
	box_selection.prop(phaenotyp, "selection_type", text="Type:")
	if phaenotyp.selection_type == "member":
		box_selection.prop(phaenotyp, "selection_key_pn", text="Key:")
	else:
		box_selection.prop(phaenotyp, "selection_key_quads", text="Key:")
		if phaenotyp.selection_key_quads in basics.QUAD_SURFACE_FIELDS:
			box_selection.prop(phaenotyp, "selection_quad_side", text="Surface")

	box_selection.prop(phaenotyp, "selection_compare", text="Compare:")
	box_selection.prop(phaenotyp, "selection_value", text="Value:")
	box_selection.prop(phaenotyp, "selection_threshold", text="Threshold:")
	box_selection.operator("wm.selection", text="Start")

def precast(layout):
	'''
	Panel for neural network.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")
	results = data.get("results")

	if basics.fitness_ready(data, for_prediction=True):
		box_precast = layout.box()
		box_precast.label(text="Precast:")			
		box_precast.prop(phaenotyp, "nn_epochs", text="Epochs:")
		box_precast.prop(phaenotyp, "nn_learning_rate", text="Learning Rate:")
		box_precast.operator("wm.precast", text="Start")
		if results:
			for name, result in results.items():
				text = name + ": " + str(round(result, 3))
				box_precast.label(text=text)

def report(layout):
	'''
	Panel for report.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	box_report = layout.box()
	box_report.label(text="Report:")

	if not bpy.data.filepath:
		box_report.label(text="Save the Blender file to export reports.")
		return
	if phaenotyp.calculation_type != "geometrical":
		if len(data["members"]) > 0:
			box_report.operator("wm.report_members", text="members")
			box_report.operator("wm.report_frames", text="frames")
		if len(data["quads"]) > 0:
			box_report.operator("wm.report_quads", text="quads")

	# if ga or gd
	if basics.fitness_ready(data):
		box_report.operator("wm.report_chromosomes", text="chromosomes")
	
		# if ga
		environment = data.get("environment")
		ga_available = environment.get("generations")
		if ga_available:
			box_report.operator("wm.report_tree", text="tree")

def diagram(layout):
	'''
	Panel for diagram.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")
	
	# show box
	individuals = data.get("individuals")
	if basics.fitness_ready(data):
		chromosome = individuals["0"].get("chromosome")
		if chromosome:
			box_diagram = layout.box()
			box_diagram.label(text="Diagram:")
			
			# get fitness
			if phaenotyp.calculation_type == "geometrical":
				for field in individuals["0"]["fitness"]:
					box_diagram.prop_enum(phaenotyp, "diagram_fitness", field)
			else:
				box_diagram.prop(phaenotyp, "diagram_fitness", text="Fitness:")
			fitness = phaenotyp.diagram_fitness
			fitness_available = individuals["0"]["fitness"].get(fitness)
			
			# get keys
			if fitness_available is None:
				box_diagram.label(text="Fitness not available")
			else:
				box_diagram.prop(phaenotyp, "diagram_key_0", text="First shape-key:")
				box_diagram.prop(phaenotyp, "diagram_key_1", text="Second shape-key")
				box_diagram.prop(phaenotyp, "diagram_scale", text="Scale")
				box_diagram.operator("wm.get_boundary_diagram", text="Get boundary")
				
				key_0 = phaenotyp.diagram_key_0
				key_1 = phaenotyp.diagram_key_1
				
				ready = True
				
				if len(chromosome) < key_0+1:
					box_diagram.label(text="First shape-key not available:")
					ready = False
					
				if len(chromosome) < key_1+1:
					box_diagram.label(text="Second shape-key not available:")
					ready = False
				
				if ready:
					box_diagram.operator("wm.diagram", text="Recreate | View")
			
def error(layout, phaenotyp_version):
	'''
	Panel for error.
	:param layout: Passed layout of phaenotyp panel.
	:param text: Passed error message as string.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	# handle error
	# all this is running because of an error in on of the panels
	# most likly this is because of a file saved in a previous version
	if data:
		process = data.get("process")
		if process:
			phaenotyp_version_file = process.get("version")
			
			box_error = layout.box()
			if phaenotyp_version_file:
				version_file = (
					phaenotyp_version_file[0],
					phaenotyp_version_file[1],
					phaenotyp_version_file[2],
					)
				
				if phaenotyp_version_file != phaenotyp_version:
					# there is an entry for version, but the version
					# but the number is not matching the current version
					box_error.label(text=(
						"This file has been created in version: "
						+ str(phaenotyp_version_file[0]) + "."
						+ str(phaenotyp_version_file[1]) + "."
						+ str(phaenotyp_version_file[2]) + "."
						+ " Please reset.")
						)
				else:
					# this should not happen
					box_error.label(text="Some conflict in versions. Please reset.")
			else:
				# there is no entry for a version but there are entries of process and data
				# it looks like this file has been created before the version control
				box_error.label(text="This file has been created in an older version. Please reset.")
		
		else:
			box_error = layout.box()
			box_error.label(text="Unknown Error. Please reset")
		
	else:
		box_error = layout.box()
		box_error.label(text="Unknown Error. Please reset")
				
def reset(layout):
	'''
	Panel for reset.
	:param layout: Passed layout of phaenotyp panel.
	'''
	context = bpy.context
	scene = context.scene
	phaenotyp = scene.phaenotyp
	frame = scene.frame_current
	data = bpy.context.scene.get("<Phaenotyp>")

	# reset data
	box_reset = layout.box()
	box_reset.operator("wm.reset", icon="TRASH", text="")
