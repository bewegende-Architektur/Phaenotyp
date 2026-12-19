import bpy
import bmesh
from . import geometry
from time import time
from datetime import timedelta
import traceback
import uuid

phaenotyp_version = (0,4,4)
blender_version = (5,0,1)

# Enable the experimental Bayesian modeling mode.
# Dependencies are bundled in the Extension ZIP; no runtime installation.
lab_usage = True
external_libs_loaded = False



def check_external_libs():
	global external_libs_loaded
	try:
		from bayes_opt import BayesianOptimization
		import matplotlib.pyplot as plt
		external_libs_loaded = True
		
	except Exception:
		external_libs_loaded = False
		
phaenotyp_name = (
	"Phänotyp " 
	+ str(phaenotyp_version[0]) + "."
	+ str(phaenotyp_version[1]) + "."
	+ str(phaenotyp_version[2])
	)

jobs = [] # list to store jobs to be calculated
jobs_total = 0 # amount of jobs in total
jobs_percentage = 0 # percentage of jobs done
time_started = 0 # first stop started at
time_elapsed = 0 # time elapsed since first job
time_left = 0 # time left based on elapsed time

is_running_jobs = False

terminal = ["", "", "", "", "", "", "", "", ""]

def print_data(text):
	"""
	Print data for debugging
	:param text: Needs a text as string (Do not pass as list)
	"""
	text = "Phaenotyp | " + text
		
	terminal.append(text)
	if len(terminal) > 10:
		terminal.pop(0)
	
	print(text)

def log_exception(context=""):
	if context:
		print_data(context)
	traceback.print_exc()

class timer:
	"""
	Class to handle the timer
	"""
	start_time = None
	
	@staticmethod
	def start():
		"""
		Start the timer
		"""
		timer.start_time = time()
	
	@staticmethod
	def stop():
		"""
		Return the elapsed time
		:return: Formated time in seconds as string
		"""
		elapsed = time() - timer.start_time        
		return " | " + str(timedelta(seconds=elapsed))
		
# Revision 3 changes moment signs, member utilization and principal directions.
RESULTS_VERSION = 3
QUAD_SURFACE_FIELDS = ("s_x", "s_y", "T_xy", "s_1", "s_2")

def current_results(data):
	"""Also guard files already open when the extension is enabled."""
	return data.get("process", {}).get("results_version") == RESULTS_VERSION

def frame_done(data, frame):
	key = str(frame)
	if not current_results(data) or not data["done"].get(key):
		return False
	result = data["frames"].get(key)
	geometrical = bpy.context.scene.phaenotyp.calculation_type == "geometrical"
	return result is not None and result.get("geometrical", False) == geometrical


def completed_frames(data, start, end):
	return {key for key, done in data["done"].items()
			if done and start <= int(key) <= end and frame_done(data, key)}

def invalidate_legacy_results(data):
	if current_results(data):
		return
	# Preserve the saved geometry, dimensions, chromosomes and old values.
	# Only a new solve may mark a frame complete again.
	for key in list(data["done"]):
		data["done"][key] = False
	data["process"]["results_version"] = RESULTS_VERSION
	if data["frames"]:
		print_data("Results from an earlier solver version require recalculation.")

COMMON_FITNESS_FIELDS = ("volume", "area", "weight", "rise", "span", "cantilever")
GEOMETRY_FIELDS = COMMON_FITNESS_FIELDS + ("length",)


def fitness_fields(p, data):
	"""Metrics usable by both the objective and its controls."""
	if p.calculation_type == "geometrical":
		fields = list(GEOMETRY_FIELDS)
		if not data["members"] and not data["quads"]:
			fields.remove("weight")
		if not data["supports"]:
			fields.remove("cantilever")
		if len(data["supports"]) < 2:
			fields.remove("span")
		return fields

	fields = list(COMMON_FITNESS_FIELDS)
	if data["members"]:
		fields.extend(("deflection_members", "average_sigma_members", "average_strain_energy"))
	if data["quads"]:
		fields.extend(("deflection_quads", "average_sigmav_quads"))
	return fields


def fitness_weights(p, data, basis=None):
	"""Use the same criteria in the numerator and denominator for every candidate."""
	weights = {}
	for field in fitness_fields(p, data):
		weight = getattr(p, "fitness_" + field)
		if weight > 0 and (basis is None or basis.get(field, 0) != 0):
			weights[field] = weight
	return weights


def chromosomes_match(data):
	keys = data["structure"].data.shape_keys
	individuals = data["individuals"]
	if not keys or len(keys.key_blocks) < 2 or "0" not in individuals:
		return False
	return all(len(ind.get("chromosome", [])) == len(keys.key_blocks) - 1
			   for ind in individuals.values())


def fitness_ready(data, *, for_prediction=False):
	individuals = data["individuals"]
	if not current_results(data) or not individuals:
		return False
	if for_prediction and not chromosomes_match(data):
		return False
	return all(
		frame_done(data, key) and data["frames"][key].get("fitness_current")
		and "weighted" in individual.get("fitness", {}) for key, individual in individuals.items())

def run_ready(scene):
	data = scene["<Phaenotyp>"]
	state = data["panel_state"]
	if scene.phaenotyp.calculation_type == "geometrical":
		return data.get("structure") is not None
	return (scene.phaenotyp.calculation_type != "-" and scene.phaenotyp.type_of_joints != "-"
			and bool(data["supports"]) and not state.get("supports_pending")
			and state["file"] and (state["members"] or state["quads"]))


def validate_run(scene):
	"""Check structural prerequisites before changing frames or queuing work."""
	if scene.phaenotyp.calculation_type == "geometrical":
		return True
	data = scene["<Phaenotyp>"]
	if not data["supports"] or data["panel_state"].get("supports_pending"):
		popup(lines=["Set or confirm supports in Setup before structural analysis."])
		return False
	for kind in ("members", "quads"):
		for index, element in data[kind].items():
			if element.get("knick_model") is None:
				popup(lines=[f"Missing buckling curve for {kind} (ID {index}).",
							 "Correct the material and reassign it in Setup."])
				return False
	return True


def optimization_enabled(scene):
	p = scene.phaenotyp
	if p.calculation_type == "geometrical":
		return False
	data = scene["<Phaenotyp>"]
	if data["quads"] and p.optimization_quads != "none":
		return True
	method = p.optimization_pn
	for member in data["members"].values():
		profile = member["profile_type"]
		if member["orientation"] == "optimize" and profile not in ("round_hollow", "round_solid"):
			return True
		if (method == "all" or (method == "pipes" and profile in ("round_hollow", "round_solid"))
				or (method == "rect" and profile in ("rect_hollow", "rect_solid"))
				or (method == "profiles" and profile == "standard_profile")
				or (method == "lsh" and profile == "large_steel_hollow")):
			return True
	return False


def create_data():
	"""
	Create scene[<Phaenotyp>] and build all basics to store data.
	All data that should be saved with the blend-file is stored here.
	Data that does not need to be available after restart is generated,
	handeled and stored by the specific function or class.
	"""
	data = bpy.context.scene["<Phaenotyp>"] = {
		"scene_id": str(uuid.uuid4()),
		"structure": None,
		"supports": {},
		"nodes": {},
		"members": {},
		"quads": {},
		"frames": {},
		"loads_v": {},
		"loads_e": {},
		"loads_f": {},
		"process": {
			"scipy_available": False,
			"results_version": RESULTS_VERSION,
			"version": phaenotyp_version
			},
		"done": {},
		"environment": {},
		"individuals": {},
		"panel_state": {
			"structure": False,
			"calculation_type": False,
			"supports": False,
			"members": False,
			"quads": False,
			"file": False
			},
		"panel_grayed": {
			"scipy": False,
			"calculation_type": False,
			"supports": False,
			"members": False,
			"quads": False,
			"loads": False
			},
		"texts": {},
		"precast": {}
	}

def sorted_keys(dict):
	'''
	Is sorting the keys of the dict (to avoid iterating like 0,10,2,3 ...)
	:param dict dict: Dictionary with keys as string
	:return: Sorted keys as integer
	'''
	keys_int = list(map(int, dict))
	sorted_int_keys = sorted(keys_int)
	return sorted_int_keys

def avoid_div_zero(a,b):
	'''
	To avoid division by zero if a force is 0.
	:param a: Can be integer or float
	:param b: Can be integer or float
	:return: Returns the result or 0 in case of division by zero.
	'''
	if b == 0:
		return 0
	else:
		return a/b

def return_max_diff_to_zero(list):
	'''
	Return the value with the highest difference to zero (for plus or minus)
	:param list: List of integers or floats
	:return: List item of given list
	'''
	list_copy = list.copy()
	list_copy.sort()

	smallest_minus = list_copy[0]
	biggest_plus = list_copy[len(list_copy)-1]

	if abs(smallest_minus) > abs(biggest_plus):
		return smallest_minus
	else:
		return biggest_plus

def delete_obj_if_existing(name):
	'''
	Delete object with given name if existing
	:param name: Name as string
	'''
	obj = bpy.data.objects.get(name)
	if obj:
		bpy.data.objects.remove(obj, do_unlink=True)

def delete_mesh_if_existing(name):
	'''
	Delete mesh with given name if existing
	:param name: Name as string
	'''
	mesh = bpy.data.meshes.get(name)
	if mesh:
		bpy.data.meshes.remove(mesh, do_unlink=True)

def delete_col_if_existing(name):
	'''
	Delete collection with given name if existing
	:param name: Name as string
	'''
	col = bpy.data.collections.get(name)
	if col:
		bpy.data.collections.remove(col, do_unlink=True)

def delete_obj_if_name_contains(text):
	'''
	Delete objectif name contains the given string.
	:param name: Name as string
	'''
	for obj in bpy.data.objects:
		if text in obj.name_full:
			bpy.data.objects.remove(obj, do_unlink=True)

def view_wireframe():
	'''
	Change view to show colored material and hide structure.
	'''
	# search for viewport
	for area in bpy.context.window.screen.areas:
		if area.type == 'VIEW_3D':
			for space in area.spaces:
				if space.type == 'VIEW_3D':
					space.shading.type = 'WIREFRAME'
					break
			break
	# hide structure
def view_vertex_colors():
	'''
	Change view to show colored material and hide structure.
	'''
	scene = bpy.context.scene
	data = scene["<Phaenotyp>"]
	p = scene.phaenotyp
	geometrical = p.calculation_type == "geometrical"
	if geometrical or data["process"].get("geometry_view"):
		# Show the evaluated shape on its own. Restore the user's display
		# settings when switching back to a structural calculation.
		for prefix in ("members", "quads", "stresslines"):
			preview = bpy.data.objects.get("<Phaenotyp>" + prefix + "_" + data["scene_id"])
			if preview:
				hide = geometrical or not getattr(p, "viz_show_" + prefix)
				preview.hide_set(hide)
				preview.hide_render = hide
		data["process"]["geometry_view"] = geometrical
	if geometrical:
		obj = data["structure"]
		obj.hide_set(False)
		obj.hide_render = False
		return
	# search for viewport
	for area in bpy.context.window.screen.areas:
		if area.type == 'VIEW_3D':
			for space in area.spaces:
				if space.type == 'VIEW_3D':
					space.shading.type = 'MATERIAL'
					break
			break

	# hide structure
	try:
		data = bpy.context.scene["<Phaenotyp>"]
		obj = data["structure"]
		obj.hide_set(True)
		obj.hide_render = True
		
		# go to object-mode to avoid confusion
		bpy.ops.object.mode_set(mode="OBJECT")
	except Exception:
		log_exception("view_vertex_colors failed")

def revert_vertex_colors():
	'''
	Change view to solid.
	'''
	bpy.context.space_data.shading.type = 'SOLID'
	
	# data is no longer available after reset
	# therefore the obj is made visible again allready in reset
	
	# try, if the user has deleted the object
	try:
		# go to object-mode to avoid confusion
		if bpy.context.active_object and bpy.ops.object.mode_set.poll():
			bpy.ops.object.mode_set(mode="OBJECT")
	except Exception:
		log_exception("revert_vertex_colors failed")
	
def popup(title = "Phaenotyp", lines=""):
	'''
	Create popup to inform user. The function is based on the answer from ChameleonScales at:
	https://blender.stackexchange.com/questions/169844/multi-line-text-box-with-popup-menu
	:param lines: List of strings to be written.
	'''
	def draw(self, context):
		for line in lines:
			self.layout.label(text=line)
	if bpy.app.background:
		print(title, lines)
		return
	bpy.context.window_manager.popup_menu(draw, title = title)

def popup_operator(title = "Phaenotyp", lines="", operator=None, text=""):
	'''
	Create popup to inform user and to run an operator. Based on the answer from ChameleonScales at:
	https://blender.stackexchange.com/questions/169844/multi-line-text-box-with-popup-menu
	:param lines: List of strings to be written.
	:param operator: Operator to start.
	:param text: Name of the operator.
	'''
	def draw(self, context):
		for line in lines:
			self.layout.label(text=line)
		self.layout.separator()
		self.layout.operator(operator, text=text)
	if bpy.app.background:
		print(title, lines)
		return
	bpy.context.window_manager.popup_menu(draw, title = title)



# check modifieres in modify or deform
# modifieres working with Phänotyp:
modifiers = {}
modifiers["ARMATURE"] = True
modifiers["CAST"] = True
modifiers["CLOTH"] = True
modifiers["COLLISION"] = True
modifiers["CURVE"] = True
modifiers["DATA_TRANSFER"] = True
modifiers["DYNAMIC_PAINT"] = True
modifiers["DISPLACE"] = True
modifiers["HOOK"] = True
modifiers["LAPLACIANDEFORM"] = True
modifiers["LATTICE"] = True
modifiers["MESH_CACHE"] = True
modifiers["MESH_DEFORM"] = True
modifiers["MESH_SEQUENCE_CACHE"] = True
modifiers["NORMAL_EDIT"] = True
modifiers["NODES"] = True
modifiers["SHRINKWRAP"] = True
modifiers["SIMPLE_DEFORM"] = True
modifiers["SMOOTH"] = True
modifiers["CORRECTIVE_SMOOTH"] = True
modifiers["LAPLACIANSMOOTH"] = True
modifiers["OCEAN"] = True
modifiers["PARTICLE_INSTANCE"] = True
modifiers["PARTICLE_SYSTEM"] = True
modifiers["SOFT_BODY"] = True
modifiers["SURFACE"] = True
modifiers["SURFACE_DEFORM"] = True
modifiers["WARP"] = True
modifiers["WAVE"] = True
modifiers["WEIGHTED_NORMAL"] = True
modifiers["UV_PROJECT"] = True
modifiers["UV_WARP"] = True
modifiers["VERTEX_WEIGHT_EDIT"] = True
modifiers["VERTEX_WEIGHT_MIX"] = True
modifiers["VERTEX_WEIGHT_PROXIMITY"] = True

# not working:
modifiers["ARRAY"] = False
modifiers["BEVEL"] = False
modifiers["BOOLEAN"] = False
modifiers["BUILD"] = False
modifiers["DECIMATE"] = False
modifiers["EDGE_SPLIT"] = False
modifiers["EXPLODE"] = False
modifiers["FLUID"] = False
modifiers["MASK"] = False
modifiers["MIRROR"] = False
modifiers["MESH_TO_VOLUME"] = False
modifiers["MULTIRES"] = False
modifiers["REMESH"] = False
modifiers["SCREW"] = False
modifiers["SKIN"] = False
modifiers["SOLIDIFY"] = False
modifiers["SUBSURF"] = False
modifiers["TRIANGULATE"] = False
modifiers["VOLUME_TO_MESH"] = False
modifiers["WELD"] = False
modifiers["WIREFRAME"] = False
modifiers["VOLUME_DISPLACE"] = False


def check_modifiers():
	'''
	Check the available modifiers of the object an give feedback.
	A popup is opened if a modifier is available that could create weird results.
	'''
	obj = bpy.context.object
	for modifiere in obj.modifiers:
		name = modifiere.type

		if name == "NODES":
			text = ["Geometry Nodes can be used but make sure that no geometry is added",
			   "or deleted during execution of Phaenotyp to avoid weird results"]
			popup(lines = text)

		elif name in modifiers:
			working = modifiers[name]
			if working == False:
				text = [
						"Modifiere with type " + str(name) + " can cause weird results.",
						"",
						"You can use this modifiers:",
						"ARMATURE, CAST, CLOTH, COLLISION, CURVE, DATA_TRANSFER,",
						"DYNAMIC_PAINT, DISPLACE, HOOK, LAPLACIANDEFORM, LATTICE,",
						"MESH_CACHE, MESH_DEFORM, MESH_SEQUENCE_CACHE, NORMAL_EDIT,",
						"NODES, SHRINKWRAP, SIMPLE_DEFORM, SMOOTH, CORRECTIVE_SMOOTH,",
						"LAPLACIANSMOOTH, OCEAN, PARTICLE_INSTANCE, PARTICLE_SYSTEM,",
						"SOFT_BODY, SURFACE, SURFACE_DEFORM, WARP, WAVE, WEIGHTED_NORMAL,",
						"UV_PROJECT, UV_WARP, VERTEX_WEIGHT_EDIT, VERTEX_WEIGHT_MIX,",
						"VERTEX_WEIGHT_PROXIMITY."
						]
				popup(lines = text)

def set_selection_for_load(self, context):
	'''
	Switch type of selection according to type of load (VERT, EDGE, FACE)
	'''
	scene = context.scene
	phaenotyp = scene.phaenotyp
	
	# switch selection mode
	if phaenotyp.load_type == "vertices":
		bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='VERT')
	if phaenotyp.load_type == "edges":
		bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='EDGE')
	if phaenotyp.load_type == "faces":
		bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='FACE')

def remap(value, left_min, left_max, right_min, right_max):
	'''
	Map the input from one domain to another just like remap domain in Rhino or map in Arduino
	'''
	# based on answer from Adam Luchjenbroers
	# https://stackoverflow.com/questions/1969240/mapping-a-range-of-values-to-another
	left_span = left_max - left_min
	if left_span == 0:
		return (right_min + right_max) / 2
	right_span = right_max - right_min
	value_scaled = float(value - left_min) / float(left_span)
	return right_min + (value_scaled * right_span)
