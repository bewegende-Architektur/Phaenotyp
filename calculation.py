import bpy
import bmesh

import sys
import os
from .Pynite import FEModel3D
from .Pynite.Section import Section
from .model_io import load_models

from numpy import array, empty, append, poly1d, polyfit, linalg, zeros
from . import basics, material, geometry
from math import sqrt, tanh, degrees, hypot, atan2, isfinite

from subprocess import Popen, PIPE, DEVNULL
import pickle
from tempfile import TemporaryDirectory

def check_scipy():
	"""
	Checking if scipy is available and is setting the value to data.
	"""
	scene = bpy.context.scene
	data = scene["<Phaenotyp>"]

	try:
		import scipy
		data["scipy_available"] = True

	except Exception:
		data["scipy_available"] = False
		basics.log_exception("scipy import failed")

def replace_data(entry):
	'''
	Will set a new entry in data.
	This is importand for setting new loads every frame et cetera.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	calculation_type = phaenotyp.calculation_type
	data = scene["<Phaenotyp>"]

	# extract key and value
	key, value = entry

	# clear and set again
	data[key] = {}
	data[key] = value

def evaluate_geometry(frame):
	"""Measure the evaluated shape once. Only a structural run needs the mesh afterwards."""
	scene = bpy.context.scene
	data = scene["<Phaenotyp>"]
	calculation_type = scene.phaenotyp.calculation_type
	geometrical = calculation_type == "geometrical"
	key = str(frame)
	basics.invalidate_legacy_results(data)
	data["done"][key] = False

	if calculation_type == "first_order_linear" and any(
			m["member_type"] != "full" for m in data["members"].values()):
		basics.jobs.clear()
		basics.popup(lines=["Tension-only and compression-only members require First order or Second order.",
							"Change the solver or reassign these members as Full."])
		return

	scene.frame_current = frame
	geometry.apply_frame_chromosome(data, frame)
	bpy.context.view_layer.update()

	try:
		geometry.update_geometry_pre()
	except ValueError as exc:
		basics.jobs.clear()
		basics.popup(lines=[str(exc), "Check the assigned member sections."])
		return

	dg = bpy.context.evaluated_depsgraph_get()
	obj = data["structure"].evaluated_get(dg)
	mesh = obj.to_mesh(preserve_all_data_layers=True, depsgraph=dg)
	keep_mesh = False
	try:
		mesh.transform(obj.matrix_world)
		mesh.update()
		vertices = mesh.vertices
		length = weight = 0.0
		for member in data["members"].values():
			start = vertices[member["vertex_0_id"]].co
			end = vertices[member["vertex_1_id"]].co
			member["length"][key] = (end - start).length
			member["weight"][key] = member["length"][key] * member["weight_A"][key]
			length += member["length"][key]
			weight += member["weight"][key]
		for index, quad in data["quads"].items():
			quad["area"][key] = mesh.polygons[int(index)].area
			quad["weight_A"][key] = material.quad_mass_per_area(quad["thickness"][key], quad["rho"])
			quad["weight"][key] = quad["area"][key] * quad["weight_A"][key]
			weight += quad["weight"][key]

		if geometrical and not data["members"]:
			length = sum((vertices[a].co - vertices[b].co).length for a, b in mesh.edge_keys)
		supports = data["supports"]
		result = {
			"volume": geometry.volume(mesh), "area": geometry.area(mesh.polygons),
			"length": length, "weight": weight, "rise": geometry.rise(vertices),
			"span": geometry.span(vertices, supports), "cantilever": geometry.cantilever(vertices, supports),
		}
		if geometrical:
			fields = basics.fitness_fields(scene.phaenotyp, data)
			data["frames"][key] = {field: result[field] for field in fields}
			data["frames"][key]["geometrical"] = True
			data["done"][key] = True
			return
		data["frames"][key] = result
		keep_mesh = True
		return obj, mesh
	finally:
		if not keep_mesh:
			obj.to_mesh_clear()


def prepare_fea_pn(frame):
	evaluated = evaluate_geometry(frame)
	if evaluated is None:
		return
	obj, mesh = evaluated
	try:
		basics.models[str(frame)] = _build_pynite_model(frame, mesh)
	finally:
		obj.to_mesh_clear()


def _build_pynite_model(frame, mesh):
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	calculation_type = phaenotyp.calculation_type
	data = scene["<Phaenotyp>"]
	vertices, edges, faces = mesh.vertices, mesh.edges, mesh.polygons
	supports, members, quads = data["supports"], data["members"], data["quads"]
	loads_v, loads_e, loads_f = data["loads_v"], data["loads_e"], data["loads_f"]

	model = FEModel3D()
	basics.timer.start()

	psf_members = phaenotyp.psf_members
	psf_quads = phaenotyp.psf_quads
	psf_loads = phaenotyp.psf_loads

	for mat in material.library:
		name = mat[0]
		E = mat[2]
		G = mat[3]
		nu = None # replace later
		rho = mat[4]
		model.add_material(name, E, G, nu, rho)

	for vertex in vertices:
		vertex_id = vertex.index
		name = str(vertex_id)
		v = vertex.co

		# flip z und y
		x = v[0] * 100 # convert to cm for calculation
		y = v[2] * 100 # convert to cm for calculation
		z = v[1] * 100 # convert to cm for calculation

		# only create Node if needed for the model
		create = False
		for member_id, member in members.items():
			if vertex_id in [member["vertex_0_id"], member["vertex_1_id"]]:
				create = True
				break

		for quad_id, quad in quads.items():
			if vertex_id in quad["vertices_ids_structure"]:
				create = True
				break

		if create:
			model.add_node(name, x,y,z)

	# define support
	for id, support in supports.items():
		# flip z und y
		model.def_support(id, support[0], support[2], support[1], support[3], support[5], support[4])

	# create members
	angles = geometry.normal_angles(mesh, members)
	for id, member in members.items():
		vertex_0_id = member["vertex_0_id"]
		vertex_1_id = member["vertex_1_id"]

		v_0 = vertices[vertex_0_id].co
		v_1 = vertices[vertex_1_id].co

		# save initial_positions to mix with deflection
		initial_positions = []
		for i in range(11):
			# Interpolate in double precision to avoid spurious displacement
			# from single-precision world-coordinate vector arithmetic.
			initial_positions.append([(v_0[j]*i + v_1[j]*(10-i))/10 for j in range(3)])
		member["initial_positions"][str(frame)] = initial_positions

		node_0 = str(vertex_0_id)
		node_1 = str(vertex_1_id)
		material_name = material.ensure_pynite_member_material(model, member)

		if member["member_type"] == "full":
			tension_only = False
			comp_only = False

		if member["member_type"] == "tension_only":
			tension_only = True
			comp_only = False

		if member["member_type"] == "comp_only":
			tension_only = False
			comp_only = True

		# create a section for every member
		# the id is similar to the member id
		section = Section(
			model, id,
			A = member["A"][str(frame)],
			Iz = member["Iy"][str(frame)], # flip x und y
			Iy = member["Iz"][str(frame)], # flip x und y
			J = member["J"][str(frame)])

		model.sections[id] = section
		
		if id in angles:
			member["angle"][str(frame)] = angles[id]
		angle = member["angle"][str(frame)]
				 
		model.add_member(
			id,	node_0, node_1,
			material_name, id,
			angle,
			tension_only=tension_only,
			comp_only=comp_only
		)

		# release Moments
		if phaenotyp.type_of_joints == "release_moments":
			model.def_releases(id,
				False, False, False, False, True, True,
				False, False, False, False, True, True)

		# add self weight
		weight_A = member["weight_A"][str(frame)]
		kN = weight_A * -0.0000981

		# add self weight as distributed load
		# flip z und y
		model.add_member_dist_load(id, "FY", kN*psf_members, kN*psf_members)

	# create quads
	for id, quad in quads.items():
		material_name = material.ensure_pynite_quad_material(model, quad)

		vertex_ids = quad["vertices_ids_structure"]

		# get thickness of frame or first
		t = quad["thickness"].get(str(frame))

		v_0 = str(vertex_ids[0])
		v_1 = str(vertex_ids[1])
		v_2 = str(vertex_ids[2])
		v_3 = str(vertex_ids[3])

		model.add_quad(id, v_0, v_1, v_2, v_3, t, material_name, kx_mod=1.0, ky_mod=1.0)

		# save position before to morph with deflection afterwards
		initial_positions = [
			vertices[vertex_ids[0]].co,
			vertices[vertex_ids[1]].co,
			vertices[vertex_ids[2]].co,
			vertices[vertex_ids[3]].co,
			]
		quad["initial_positions"][str(frame)] = initial_positions

		weight = quad["weight"][str(frame)]
		# kg to kN, split over four nodes. Only the load gets the safety factor.
		for vertex_id in vertex_ids:
			model.add_node_load(str(vertex_id), 'FY', -weight * 0.00981 * psf_quads / 4)

	# add loads
	for id, load in loads_v.items():
		# flip z und y
		model.add_node_load(id, 'FX', load[0] * psf_loads)
		model.add_node_load(id, 'FY', load[2] * psf_loads)
		model.add_node_load(id, 'FZ', load[1] * psf_loads)
		
		# Swapping Y and Z reverses handedness. Moments (r × F) are
		# axial vectors, so all three mapped components change sign.
		model.add_node_load(id, 'MX', -load[3] * psf_loads)
		model.add_node_load(id, 'MY', -load[5] * psf_loads)
		model.add_node_load(id, 'MZ', -load[4] * psf_loads)

	for id, load in loads_e.items():
		# flip z und y
		model.add_member_dist_load(id, 'FX', load[0]*0.01 * psf_loads, load[0]*0.01 * psf_loads) # m to cm
		model.add_member_dist_load(id, 'FY', load[2]*0.01 * psf_loads, load[2]*0.01 * psf_loads) # m to cm
		model.add_member_dist_load(id, 'FZ', load[1]*0.01 * psf_loads, load[1]*0.01 * psf_loads) # m to cm
		
		# flip z und y
		model.add_member_dist_load(id, 'Fx', load[3]*0.01 * psf_loads, load[3]*0.01 * psf_loads) # m to cm
		model.add_member_dist_load(id, 'Fy', load[5]*0.01 * psf_loads, load[5]*0.01 * psf_loads) # m to cm
		model.add_member_dist_load(id, 'Fz', load[4]*0.01 * psf_loads, load[4]*0.01 * psf_loads) # m to cm

	edge_ids = {edge.key: str(edge.index) for edge in edges} if loads_f else {}
	for id, load in loads_f.items():
		face = faces[int(id)]
		# Integrate the three pressures once in Blender coordinates, then
		# swap Y/Z and share the resultant between nodes or boundary edges.
		force = face.normal * (load[0] * face.area)
		force.z += load[1] * geometry.area_projected(face, vertices) + load[2] * face.area
		force *= psf_loads
		components = (("FX", force.x), ("FY", force.z), ("FZ", force.y))
		quad = quads.get(id)
		if quad:
			nodes = quad["vertices_ids_structure"]
			for node in nodes:
				for axis, value in components:
					model.add_node_load(str(node), axis, value / len(nodes))
		else:
			keys = face.edge_keys
			lengths, _ = geometry.perimeter(keys, vertices)
			for key, length in zip(keys, lengths):
				# Uniform line load in kN/cm, equal share per edge.
				for axis, value in components:
					w = value / (len(keys) * length * 100)
					model.add_member_dist_load(edge_ids[key], axis, w, w)

	# get duration
	text = calculation_type + " preparation for frame " + str(frame) + " done"
	text +=  basics.timer.stop()
	basics.print_data(text)

	return model


def run_mp(models):
	'''
	Is calculating the given models, pickles them for mp.
	:param models: Needs a list of models from any prepare_fea as dict with frame as key.
	:return models: Returns the calculated models as dict with the frame as key.
	'''
	if bpy.context.scene.phaenotyp.calculation_type not in {
			"first_order", "first_order_linear", "second_order"}:
		basics.jobs.clear()
		basics.popup(lines=["Choose a supported structural solver before calculating."])
		return
	# get pathes
	if not bpy.data.filepath:
		basics.feas = {}
		basics.jobs.clear()
		basics.popup(lines=["Please save the Blender file before running a calculation."])
		return
	basics.feas = {}
	# One private exchange directory per call, even for two copies of the same file.
	name = os.path.splitext(os.path.basename(bpy.data.filepath))[0][:40]
	try:
		with TemporaryDirectory(prefix="Phaenotyp-" + name + "-") as directory:
			_run_worker(models, directory)
	except OSError:
		basics.jobs.clear()
		basics.log_exception("Worker directory unavailable")
		basics.popup(lines=["Could not use the temporary calculation directory."])


def _run_worker(models, directory_blend):
	path_script = os.path.join(os.path.dirname(__file__), "mp.py")
	path_python = sys.executable
	path_import = directory_blend + "/Phaenotyp-return_mp.p"
	try:
		# pickle models to file
		path_export = directory_blend + "/Phaenotyp-export_mp.p"
		with open(path_export, 'wb') as export_models:
			pickle.dump(models, export_models)

		# scipy_available to pass forward
		if bpy.context.scene["<Phaenotyp>"]["scipy_available"] and bpy.context.scene.phaenotyp.use_scipy:
			scipy_available = "True" # as string
		else:
			scipy_available = "False" # as string

		# calculation_type
		scene = bpy.context.scene
		phaenotyp = scene.phaenotyp
		calculation_type = phaenotyp.calculation_type

		task = [path_python, path_script, directory_blend, scipy_available, calculation_type]
		worker_env = os.environ.copy()
		if scipy_available == "True":
			# Wheels are configured by Blender, not by the standalone interpreter.
			# Pass their directory only to this worker and its children.
			import scipy
			wheel_site = os.path.dirname(os.path.dirname(scipy.__file__))
			worker_env["PYTHONPATH"] = os.pathsep.join(filter(None, (
				wheel_site, worker_env.get("PYTHONPATH", ""))))
		p = Popen(task, stdout=DEVNULL, stderr=PIPE, env=worker_env)
		_, errors = p.communicate()
	except Exception:
		basics.jobs.clear()
		basics.log_exception("Multiprocessing calculation could not be started")
		basics.popup(lines=["Calculation failed. See the console for details."])
		return

	if errors:
		print(errors.decode("utf-8", errors="replace"))
	if p.returncode != 0 or not os.path.exists(path_import):
		basics.jobs.clear()
		print("Phaenotyp | Multiprocessing calculation failed (exit code %s):" % p.returncode)
		if not os.path.exists(path_import):
			print("No result file was written.")
		if errors and b"stiffness matrix is singular" in errors.lower():
			basics.popup(lines=[
				"Calculation failed: the solver reports an unstable structure.",
				"Check supports, member connections and moment releases.",
				"See the console for details."])
		else:
			basics.popup(lines=["Calculation failed. See the console for details."])
		return

	# get models back from mp
	try:
		with open(path_import, 'rb') as file:
			imported_models = load_models(file, __package__ + ".Pynite")
		if set(imported_models) != set(models):
			raise ValueError("Incomplete multiprocessing results")
	except Exception:
		basics.jobs.clear()
		basics.log_exception("Multiprocessing result could not be loaded")
		basics.popup(lines=["Calculation failed. See the console for details."])
		return

	basics.feas = imported_models

# Keep the existing 5% warning tolerance for every stress check.
STRESS_TOLERANCE = 1.05


def _buckling_limit(element, slenderness):
	limit = element["acceptable_sigma"]
	if slenderness is not None and slenderness > 20:
		curve = poly1d(polyfit(material.kn_lamda, element["knick_model"], 6))
		fitted = float(curve(min(slenderness, 250)))
		if fitted <= 0 or not isfinite(fitted):
			# A polynomial can overshoot even when the custom table is positive.
			from numpy import interp
			fitted = float(interp(slenderness, material.kn_lamda, element["knick_model"]))
		limit = min(limit, fitted)
	return limit


def _check_member(member, frame, length):
	"""Use the same controlling limit for utilization and the buckling warning."""
	slenderness = None
	if min(member["axial"][frame]) < -1e-9:
		radius = min(member["ir_y"][frame], member["ir_z"][frame])
		slenderness = length * member["buckling_resolution"] * 0.5 / radius
	limit = _buckling_limit(member, slenderness)
	member["lamda"][frame] = slenderness
	member["acceptable_sigma_buckling"][frame] = limit
	member["utilization"][frame] = max(
		abs(member["max_long_stress"][frame]) / limit,
		max(member["max_tau_shear_y"][frame], member["max_tau_shear_z"][frame]) / member["acceptable_shear"],
		member["max_tau_torsion"][frame] / member["acceptable_torsion"],
	)
	member["overstress"][frame] = (
		(slenderness is not None and slenderness > 250)
		or member["utilization"][frame] > STRESS_TOLERANCE
	)


def interweave_results_pn(frame):
	'''
	Function to integrate the results of PyNite.
	:param feas: Feas as dict with frame as key.
	:param members: Pass the members from <Phaenotyp>
	'''
	scene = bpy.context.scene
	data = scene["<Phaenotyp>"]
	phaenotyp = scene.phaenotyp
	calculation_type = phaenotyp.calculation_type
	members = data["members"]
	quads = data["quads"]

	frame = str(frame)
	model = basics.feas[frame]
	basics.timer.start()

	for id in members:
		member = members[id]
		model_member = model.members[id]

		L = model_member.L() # Member length
		T = model_member.T() # Member local transformation matrix

		axial = []
		moment_y = []
		moment_z = []
		shear_y = []
		shear_z = []
		torque = []

		for i in range(11): # get the forces at 11 positions and
			x = L/10*i

			axial_pos = model_member.axial(x) * (-1) # Druckkraft minus
			axial.append(axial_pos)
			
			# flip z und y
			moment_y_pos = model_member.moment("Mz", x)
			moment_y.append(moment_y_pos)
			
			# flip z und y
			moment_z_pos = model_member.moment("My", x)
			moment_z.append(moment_z_pos)
			
			# flip z und y
			shear_y_pos = model_member.shear("Fz", x)
			shear_y.append(shear_y_pos)
			
			# flip z und y
			shear_z_pos = model_member.shear("Fy", x)
			shear_z.append(shear_z_pos)

			torque_pos = model_member.torque(x)
			torque.append(torque_pos)

		member["axial"][frame] = axial
		member["moment_y"][frame] = moment_y
		member["moment_z"][frame] = moment_z
		member["shear_y"][frame] = shear_y
		member["shear_z"][frame] = shear_z
		member["torque"][frame] = torque
		
		# access variables once
		profile_type = member["profile_type"]
		height = member["height"][frame]
		width = member["width"][frame]
		wall_thickness = member["wall_thickness"][frame]
		A = member["A"][frame]
		J = member["J"][frame]
		Do = member["height"][frame]
		Iy = member["Iy"][frame]
		Iz = member["Iz"][frame]
		
		if profile_type in ["round_hollow", "round_solid"]:
			# buckling
			member["ir_y"][frame] = sqrt(Iy/A) # cm
			member["ir_z"][frame] = sqrt(Iz/A) # cm


			# modulus from the moments of area
			# Wy and Wz are the same within a pipe
			member["Wy"][frame] = member["Iy"][frame]/(Do/2)

			# polar modulus of torsion
			WJ = J/(Do/2)

			# calculation of the longitudinal stresses
			long_stress = []
			for i in range(11): # get the stresses at 11 positions and
				moment_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				if axial[i] > 0:
					s = axial[i]/A + moment_h/member["Wy"][frame]
				else:
					s = axial[i]/A - moment_h/member["Wy"][frame]
				long_stress.append(s)

			# get max stress of the beam
			# (can be positive or negative)
			member["long_stress"][frame] = long_stress
			member["max_long_stress"][frame] = basics.return_max_diff_to_zero(long_stress) #  -> is working as fitness

			# calculation of the shear stresses from shear force
			# (always positive)
			tau_shear = []

			for i in range(11): # get the stresses at 11 positions and
				s_h = sqrt(shear_y[i]**2+shear_z[i]**2)
				tau = 1.333 * s_h/A # for pipes
				tau_shear.append(tau) # Schubspannung

			# get max shear stress of shear force of the beam
			# shear stress is mostly small compared to longitudinal
			# in common architectural usage and only importand with short beam length
			member["tau_shear_y"][frame] = tau_shear  # Schubspannung
			member["tau_shear_z"][frame] = tau_shear
			member["max_tau_shear_y"][frame] = max(tau_shear)  # max Schubspannung
			member["max_tau_shear_z"][frame] = max(tau_shear)  # max Schubspannung

			# Exact outer-fibre stress T*r/J for both solid and hollow circles.
			tau_torsion = [abs(t / WJ) for t in torque]

			# get max torsion stress of the beam
			member["tau_torsion"][frame] = tau_torsion  # Torsionsspannungen
			member["max_tau_torsion"][frame] = max(tau_torsion)  # max Torsionsspannungen

			# torsion stress is mostly small compared to longitudinal
			# combine shear and torque
			# (always positiv)
			sum_tau = []  # Schub und Torsion überlagerbar
			for i in range(11): # get the stresses at 11 positions and
				tau = tau_shear[i] + tau_torsion[i]
				sum_tau.append(tau)

			member["sum_tau"][frame] = sum_tau
			member["max_sum_tau"][frame] = max(sum_tau)

			member["sigma"][frame] = member["long_stress"][frame]
			member["max_sigma"][frame] = member["max_long_stress"][frame]

			_check_member(member, frame, L)

			# lever_arm
			lever_arm = []
			moment_h = []
			for i in range(11):
				# moment_h
				m_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				moment_h.append(m_h)

				# to avoid division by zero
				if member["axial"][frame][i] < 0.1: # überprüfen ev kleiner
					lv = m_h / 0.1
				else:
					lv = m_h / member["axial"][frame][i]

				lv = abs(lv) # absolute highest value within member
				lever_arm.append(lv)

			member["moment_h"][frame] = moment_h
			member["lever_arm"][frame] = lever_arm
			member["max_lever_arm"][frame] = max(lever_arm)


			# Einführung in die Technische Mechanik - Festigkeitslehre, H.Balke, Springer 2010
			normalkraft_energy=[]
			moment_energy=[]
			strain_energy = []

			for i in range(10): # get the energie at 10 positions for 10 section
				# Berechnung der strain_energy für Normalkraft
				ne = (axial[i]**2)*(L/10)/(2*member["E"]*A)
				normalkraft_energy.append(ne)

				# Berechnung der strain_energy für Moment
				moment_hq = moment_y[i]**2 + moment_z[i]**2 # hier ist das quadrat
				# me = (moment_hq * L/10) / (member["E"] * member["Wy"][frame] * Do) # meue Formel nun, noch überprüfen ob gleich (2 statt Do)
				me = (moment_hq * L/10) / (member["E"] * member["Iy"][frame] * 2) # laut https://roymech.org/Useful_Tables/Beams/Strain_Energy.html
				moment_energy.append(me)

				# Summe von Normalkraft und Moment-Verzerrunsenergie
				value = ne + me
				strain_energy.append(value)

			member["strain_energy"][frame] = strain_energy
			member["normal_energy"][frame] = normalkraft_energy
			member["moment_energy"][frame] = moment_energy

		if profile_type == "rect_hollow":			
			# buckling
			member["ir_y"][frame] = sqrt(Iy/A)
			member["ir_z"][frame] = sqrt(Iz/A)
			

			# modulus from the moments of area

			member["Wy"][frame] = member["Iy"][frame]/(height/2)
			member["Wz"][frame] = member["Iz"][frame]/(width/2)

			# calculation of the longitudinal stresses
			long_stress = []
			for i in range(11): # get the stresses at 11 positions and
				# moment_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				if axial[i] > 0:
					s = axial[i]/A + abs(moment_y[i]/member["Wy"][frame]) + abs(moment_z[i]/member["Wz"][frame])
				else:
					s = axial[i]/A - abs(moment_y[i]/member["Wy"][frame]) - abs(moment_z[i]/member["Wz"][frame])
				long_stress.append(s)

			# get max stress of the beam
			# (can be positive or negative)
			member["long_stress"][frame] = long_stress
			member["max_long_stress"][frame] = basics.return_max_diff_to_zero(long_stress) #  -> is working as fitness

			# calculation of the shear stresses from shear force
			tau_shear_y = [] # nun zwei Scherspannungen
			tau_shear_z = []

			for i in range(11): # get the stresses at 11 positions and
				# in y Richrtung
				s_y = member["shear_y"][frame][i]
				s_z = member["shear_z"][frame][i]
				
				tau_y = abs(1.0 * s_y/A) # for hollow rectangle, maximale tritt in Mitte auf,
				tau_shear_y.append(tau_y)
				tau_z = abs( 1.0 * s_z/A) # for hollow rectangle, maximale tritt in Mitte auf wird maßgebend sein, ev die größere für Schubbemessun nehmen
				tau_shear_z.append(tau_z)

			# get max shear stress of shear force of the beam
			# shear stress is mostly small compared to longitudinal, in common architectural usage and only importand with short beam lenght
			member["tau_shear_y"][frame] = tau_shear_y  # jetzt x und z
			member["tau_shear_z"][frame] = tau_shear_z # wird maßgebend sein
			member["max_tau_shear_y"][frame] = max(tau_shear_y)
			member["max_tau_shear_z"][frame] = max(tau_shear_z) # wird maßgebend sein, ev nur das größere ausweisen

			# Calculation of the torsion stresses
			_, modulus = material.box_torsion(profile_type, height, width, wall_thickness)
			tau_torsion = [abs(t / modulus) for t in torque]

			# get max torsion stress of the beam
			member["tau_torsion"][frame] = tau_torsion
			member["max_tau_torsion"][frame] = max(tau_torsion)

			# calculation of the shear stresses from shear force and torsion
			# (always positiv)
			sum_tau = []  # Schub und Torsion überlagerbar
			for i in range(11): # get the stresses at 11 positions and
				tau = tau_shear_z[i] + tau_torsion[i] # nur Schub aus Qz und Torsionsspannung an der Längsseite überlagert, da maßgebden
				sum_tau.append(tau)

			member["sum_tau"][frame] = sum_tau
			member["max_sum_tau"][frame] = max(sum_tau)
			
			# check out: http://www.bs-wiki.de/mediawiki/index.php?title=Festigkeitsberechnung
			member["sigma"][frame] = member["long_stress"][frame]
			member["max_sigma"][frame] = member["max_long_stress"][frame]

			_check_member(member, frame, L)

			# lever_arm
			lever_arm = []  # noch nicht überarbeitet
			moment_h = []  # noch nicht überarbeitet
			for i in range(11):
				# moment_h
				m_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				moment_h.append(m_h)

				# to avoid division by zero
				if member["axial"][frame][i] < 0.1:
					lv = m_h / 0.1
				else:
					lv = m_h / member["axial"][frame][i]

				lv = abs(lv) # absolute highest value within member
				lever_arm.append(lv)

			member["moment_h"][frame] = moment_h
			member["lever_arm"][frame] = lever_arm
			member["max_lever_arm"][frame] = max(lever_arm)


			# Einführung in die Technische Mechanik - Festigkeitslehre, H.Balke, Springer 2010
			normalkraft_energy = []
			moment_energy = []
			strain_energy = []

			for i in range(10): # get the energie at 10 positions for 10 section
				# Berechnung der strain_energy für Normalkraft
				ne = (axial[i]**2)*(L/10)/(2*member["E"]*A)
				normalkraft_energy.append(ne)

				# Berechnung der strain_energy für Moment
				# moment_hq = moment_y[i]**2+moment_z[i]**2
				moment_y = member["moment_y"][frame][i]
				moment_z = member["moment_z"][frame][i]
				me = (moment_y**2 * L/10) / (2 * member["E"] * member["Iy"][frame]) + (moment_z**2 * L/10) / (2 * member["E"] * member["Iz"][frame]) # KD 2025-09_26
				#  nach https://roymech.org/Useful_Tables/Beams/Strain_Energy.html
				moment_energy.append(me)

				# Summe von Normalkraft und Moment-Verzerrunsenergie
				value = ne + me
				strain_energy.append(value)

			member["strain_energy"][frame] = strain_energy
			member["normal_energy"][frame] = normalkraft_energy
			member["moment_energy"][frame] = moment_energy

		if profile_type == "rect_solid":
			# buckling
			member["ir_y"][frame] = sqrt(Iy/A)
			member["ir_z"][frame] = sqrt(Iz/A)

			# modulus from the moments of area
			member["Wy"][frame] = member["Iy"][frame]/(height/2)
			member["Wz"][frame] = member["Iz"][frame]/(width/2)

			# b = längere Seite, t = kürzere Seite
			b = max(width, height)
			t = min(width, height)

			# The approximation assumes a long-to-short side ratio >= 1.
			ratio = b / t
			c1 = (1 - 0.63 / ratio + 0.052 / ratio**5) / 3
			c2 = 1 - 0.65 / (1 + ratio**3)
			Wt = c1 * b * t**2 / c2
			
			# calculation of the longitudinal stresses
			long_stress = []
			for i in range(11): # get the stresses at 11 positions and
				# moment_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				if axial[i] > 0:
					s = axial[i]/A + abs(moment_y[i]/member["Wy"][frame]) + abs(moment_z[i]/member["Wz"][frame])
				else:
					s = axial[i]/A - abs(moment_y[i]/member["Wy"][frame]) - abs(moment_z[i]/member["Wz"][frame])
				long_stress.append(s)

			# get max stress of the beam
			# (can be positive or negative)
			member["long_stress"][frame] = long_stress
			member["max_long_stress"][frame] = basics.return_max_diff_to_zero(long_stress) #  -> is working as fitness

			# calculation of the shear stresses from shear force

			tau_shear_y = []
			tau_shear_z = []
			for i in range(11): # get the stresses at 11 positions and
				# in y Richrtung
				s_y = member["shear_y"][frame][i]
				s_z = member["shear_z"][frame][i]

				tau_y = abs(1.5 * s_y/A) # for solid rectangle, maximale tritt in Mitte auf
				tau_shear_y.append(tau_y)
				tau_z = abs(1.5 * s_z/A) # for solid rectangle, maximale tritt in Mitte auf
				tau_shear_z.append(tau_z)

			# get max shear stress of shear force of the beam
			# shear stress is mostly small compared to longitudinal, in common architectural usage and only importand with short beam lenght
			member["tau_shear_y"][frame] = tau_shear_y  # jetzt y und z
			member["tau_shear_z"][frame] = tau_shear_z # wird maßgebend sein, ev die größere für Schubbemessun nehmen
			member["max_tau_shear_y"][frame] = max(tau_shear_y) # jetzt y und z
			member["max_tau_shear_z"][frame] = max(tau_shear_z) # jetzt y und z, ev nur das größere ausweisen

			# Calculation of the torsion stresses
			tau_torsion = []
			for i in range(11): # get the stresses at 11 positions and
				tau = abs(torque[i]/Wt) # die größte Torsionsspannung ist am Rand der längeren Seite, nur diese wird berechnet
				tau_torsion.append(tau)

			# get max torsion stress of the beam
			member["tau_torsion"][frame] = tau_torsion
			member["max_tau_torsion"][frame] = max(tau_torsion)
			
			sum_tau = []  # Schub und Torsion überlagerbar
			for i in range(11): # get the stresses at 11 positions and
				tau = tau_shear_z[i] + tau_torsion[i] # nur Schub aus Qz und Torsionsspannung an der Längsseite überlagert, da maßgebden
				sum_tau.append(tau)

			member["sum_tau"][frame] = sum_tau
			member["max_sum_tau"][frame] = max(sum_tau)
			
			member["sigma"][frame] = member["long_stress"][frame]
			member["max_sigma"][frame] = member["max_long_stress"][frame]

			_check_member(member, frame, L)

			# lever_arm
			lever_arm = []  # noch nicht überarbeitet
			moment_h = []  # noch nicht überarbeitet
			for i in range(11):
				# moment_h
				m_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				moment_h.append(m_h)

				# to avoid division by zero
				if member["axial"][frame][i] < 0.1:
					lv = m_h / 0.1
				else:
					lv = m_h / member["axial"][frame][i]

				lv = abs(lv) # absolute highest value within member
				lever_arm.append(lv)

			member["moment_h"][frame] = moment_h
			member["lever_arm"][frame] = lever_arm
			member["max_lever_arm"][frame] = max(lever_arm)


			# Einführung in die Technische Mechanik - Festigkeitslehre, H.Balke, Springer 2010
			normalkraft_energy=[]
			moment_energy=[]
			strain_energy = []

			for i in range(10): # get the energie at 10 positions for 10 section
				# Berechnung der strain_energy für Normalkraft
				ne = (axial[i]**2)*(L/10)/(2*member["E"]*A)
				normalkraft_energy.append(ne)

				# Berechnung der strain_energy für Moment
				# moment_hq = moment_y[i]**2+moment_z[i]**2
				moment_y = member["moment_y"][frame][i]
				moment_z = member["moment_z"][frame][i]

				me = (moment_y**2 * L/10) / (2 * member["E"] * member["Iy"][frame]) + (moment_z**2 * L/10) / (2 * member["E"] * member["Iz"][frame]) # KD 2025-09_26
				#  nach https://roymech.org/Useful_Tables/Beams/Strain_Energy.html
				moment_energy.append(me)

				# Summe von Normalkraft und Moment-Verzerrunsenergie
				value = ne + me
				strain_energy.append(value)

			member["strain_energy"][frame] = strain_energy
			member["normal_energy"][frame] = normalkraft_energy
			member["moment_energy"][frame] = moment_energy

		if profile_type == "standard_profile":
			# noch Höhe, Breite und Flanschdicke notwendig
			# Torsionsträgheitsmoment nicht notwendig, da direkt mit Formel berechnet
			# buckling
			member["ir_y"][frame] = sqrt(Iy/A)
			member["ir_z"][frame] = sqrt(Iz/A)
			

			# modulus from the moments of area
			member["Wy"][frame] = member["Iy"][frame]/(height/2)
			member["Wz"][frame] = member["Iz"][frame]/(width/2)

			# calculation of the longitudinal stresses
			long_stress = []
			for i in range(11): # get the stresses at 11 positions and
				# moment_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				if axial[i] > 0:
					s = axial[i]/A + abs(moment_y[i]/member["Wy"][frame]) + abs(moment_z[i]/member["Wz"][frame])
				else:
					s = axial[i]/A - abs(moment_y[i]/member["Wy"][frame]) - abs(moment_z[i]/member["Wz"][frame])
				long_stress.append(s)

			# get max stress of the beam
			# (can be positive or negative)
			member["long_stress"][frame] = long_stress
			member["max_long_stress"][frame] = basics.return_max_diff_to_zero(long_stress) #  -> is working as fitness

			tau_shear_y = []
			tau_shear_z = []

			for i in range(11): # get the stresses at 11 positions and
				s_y = member["shear_y"][frame][i]
				s_z = member["shear_z"][frame][i]

				tau_y = abs(1.0 * s_y/A) # for I-Traeger maximale tritt in Steg auf, wegen Horizontallwirkung kaum massgebend
				tau_shear_y.append(tau_y)
				tau_z = abs(1.0 * s_z/A) # ev noch korrigieren,
				tau_shear_z.append(tau_z)

			# get max shear stress of shear force of the beam
			# shear stress is mostly small compared to longitudinal, in common architectural usage and only importand with short beam lenght
			member["tau_shear_y"][frame] = tau_shear_y  # jetzt x und z
			member["tau_shear_z"][frame] = tau_shear_z #  wid maßgebend sein
			member["max_tau_shear_y"][frame] = max(tau_shear_y)
			member["max_tau_shear_z"][frame] = max(tau_shear_z) # ev nur dieses ausweisen

			# Uniform Saint-Venant torsion of an open I section, without
			# restrained warping. Catalogue thicknesses in mm, J in cm⁴.
			profile = next(row for row in material.profiles if row[0] == member["profile"][frame])
			thickest = 0.1 * max(profile[4], profile[5])
			tau_torsion = [abs(t) * thickest / J for t in torque]

			# get max torsion stress of the beam
			member["tau_torsion"][frame] = tau_torsion
			member["max_tau_torsion"][frame] = max(tau_torsion)

			# calculation of the shear stresses from shear force and torsion
			# (always positiv)
			sum_tau = []  # Schub und Torsion überlagerbar
			for i in range(11): # get the stresses at 11 positions and
				tau = tau_shear_z[i]  # nur Schub aus Qz, keine Torsion, da an anderer Stelle
				sum_tau.append(tau)

			member["sum_tau"][frame] = sum_tau
			member["max_sum_tau"][frame] = max(sum_tau)

			member["sigma"][frame] = member["long_stress"][frame]
			member["max_sigma"][frame] = member["max_long_stress"][frame]

			_check_member(member, frame, L)

			# lever_arm
			lever_arm = []  # noch nicht überarbeitet
			moment_h = []  # noch nicht überarbeitet
			for i in range(11):
				# moment_h
				m_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				moment_h.append(m_h)

				# to avoid division by zero
				if member["axial"][frame][i] < 0.1:
					lv = m_h / 0.1
				else:
					lv = m_h / member["axial"][frame][i]

				lv = abs(lv) # absolute highest value within member
				lever_arm.append(lv)

			member["moment_h"][frame] = moment_h
			member["lever_arm"][frame] = lever_arm
			member["max_lever_arm"][frame] = max(lever_arm)


			# Einführung in die Technische Mechanik - Festigkeitslehre, H.Balke, Springer 2010
			normalkraft_energy=[]
			moment_energy=[]
			strain_energy = []

			for i in range(10): # get the energie at 10 positions for 10 section
				# Berechnung der strain_energy für Normalkraft
				ne = (axial[i]**2)*(L/10)/(2*member["E"]*A)
				normalkraft_energy.append(ne)

				# Berechnung der strain_energy für Moment
				# moment_hq = moment_y[i]**2+moment_z[i]**2
				moment_y = member["moment_y"][frame][i]
				moment_z = member["moment_z"][frame][i]
				me = (moment_y**2 * L/10) / (2 * member["E"] * member["Iy"][frame]) + (moment_z**2 * L/10) / (2 * member["E"] * member["Iz"][frame]) # KD 2025-09_26

				#  nach https://roymech.org/Useful_Tables/Beams/Strain_Energy.html
				moment_energy.append(me)

				# Summe von Normalkraft und Moment-Verzerrunsenergie
				value = ne + me
				strain_energy.append(value)

			member["strain_energy"][frame] = strain_energy
			member["normal_energy"][frame] = normalkraft_energy
			member["moment_energy"][frame] = moment_energy

		if profile_type == "large_steel_hollow":			
			# buckling
			member["ir_y"][frame] = sqrt(Iy/A)
			member["ir_z"][frame] = sqrt(Iz/A)
			

			# modulus from the moments of area

			member["Wy"][frame] = member["Iy"][frame]/(height/2)
			member["Wz"][frame] = member["Iz"][frame]/(width/2)

			# calculation of the longitudinal stresses
			long_stress = []
			for i in range(11): # get the stresses at 11 positions and
				# moment_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				if axial[i] > 0:
					s = axial[i]/A + abs(moment_y[i]/member["Wy"][frame]) + abs(moment_z[i]/member["Wz"][frame])
				else:
					s = axial[i]/A - abs(moment_y[i]/member["Wy"][frame]) - abs(moment_z[i]/member["Wz"][frame])
				long_stress.append(s)

			# get max stress of the beam
			# (can be positive or negative)
			member["long_stress"][frame] = long_stress
			member["max_long_stress"][frame] = basics.return_max_diff_to_zero(long_stress) #  -> is working as fitness

			# calculation of the shear stresses from shear force
			tau_shear_y = [] # nun zwei Scherspannungen
			tau_shear_z = []

			for i in range(11): # get the stresses at 11 positions and
				# in y Richrtung
				s_y = member["shear_y"][frame][i]
				s_z = member["shear_z"][frame][i]
				
				tau_y = abs(1.0 * s_y/A) # for hollow rectangle, maximale tritt in Mitte auf,
				tau_shear_y.append(tau_y)
				tau_z = abs( 1.0 * s_z/A) # for hollow rectangle, maximale tritt in Mitte auf wird maßgebend sein, ev die größere für Schubbemessun nehmen
				tau_shear_z.append(tau_z)

			# get max shear stress of shear force of the beam
			# shear stress is mostly small compared to longitudinal, in common architectural usage and only importand with short beam lenght
			member["tau_shear_y"][frame] = tau_shear_y  # jetzt x und z
			member["tau_shear_z"][frame] = tau_shear_z # wird maßgebend sein
			member["max_tau_shear_y"][frame] = max(tau_shear_y)
			member["max_tau_shear_z"][frame] = max(tau_shear_z) # wird maßgebend sein, ev nur das größere ausweisen

			# Calculation of the torsion stresses
			_, modulus = material.box_torsion(profile_type, height, width, wall_thickness)
			tau_torsion = [abs(t / modulus) for t in torque]

			# get max torsion stress of the beam
			member["tau_torsion"][frame] = tau_torsion
			member["max_tau_torsion"][frame] = max(tau_torsion)

			# calculation of the shear stresses from shear force and torsion
			# (always positiv)
			sum_tau = []  # Schub und Torsion überlagerbar
			for i in range(11): # get the stresses at 11 positions and
				tau = tau_shear_z[i] + tau_torsion[i] # nur Schub aus Qz und Torsionsspannung an der Längsseite überlagert, da maßgebden
				sum_tau.append(tau)

			member["sum_tau"][frame] = sum_tau
			member["max_sum_tau"][frame] = max(sum_tau)
			
			# check out: http://www.bs-wiki.de/mediawiki/index.php?title=Festigkeitsberechnung
			member["sigma"][frame] = member["long_stress"][frame]
			member["max_sigma"][frame] = member["max_long_stress"][frame]

			_check_member(member, frame, L)

			# lever_arm
			lever_arm = []  # noch nicht überarbeitet
			moment_h = []  # noch nicht überarbeitet
			for i in range(11):
				# moment_h
				m_h = sqrt(moment_y[i]**2+moment_z[i]**2)
				moment_h.append(m_h)

				# to avoid division by zero
				if member["axial"][frame][i] < 0.1:
					lv = m_h / 0.1
				else:
					lv = m_h / member["axial"][frame][i]

				lv = abs(lv) # absolute highest value within member
				lever_arm.append(lv)

			member["moment_h"][frame] = moment_h
			member["lever_arm"][frame] = lever_arm
			member["max_lever_arm"][frame] = max(lever_arm)


			# Einführung in die Technische Mechanik - Festigkeitslehre, H.Balke, Springer 2010
			normalkraft_energy = []
			moment_energy = []
			strain_energy = []

			for i in range(10): # get the energie at 10 positions for 10 section
				# Berechnung der strain_energy für Normalkraft
				ne = (axial[i]**2)*(L/10)/(2*member["E"]*A)
				normalkraft_energy.append(ne)

				# Berechnung der strain_energy für Moment
				# moment_hq = moment_y[i]**2+moment_z[i]**2
				moment_y = member["moment_y"][frame][i]
				moment_z = member["moment_z"][frame][i]
				me = (moment_y**2 * L/10) / (2 * member["E"] * member["Iy"][frame]) + (moment_z**2 * L/10) / (2 * member["E"] * member["Iz"][frame]) # KD 2025-09_26
				#  nach https://roymech.org/Useful_Tables/Beams/Strain_Energy.html
				moment_energy.append(me)

				# Summe von Normalkraft und Moment-Verzerrunsenergie
				value = ne + me
				strain_energy.append(value)

			member["strain_energy"][frame] = strain_energy
			member["normal_energy"][frame] = normalkraft_energy
			member["moment_energy"][frame] = moment_energy

		# deflection
		deflection = []

		# --> taken from pyNite VisDeformedMember: https://github.com/JWock82/PyNite
		# Store physical displacements; magnification belongs to visualization only.
		scale_factor = 1.0

		cos_x = array([T[0,0:3]]) # Direction cosines of local x-axis
		cos_y = array([T[1,0:3]]) # Direction cosines of local y-axis
		cos_z = array([T[2,0:3]]) # Direction cosines of local z-axis

		DY_plot = empty((0, 3))
		DZ_plot = empty((0, 3))

		for i in range(11):
			# Calculate the local y-direction displacement
			dy_tot = model_member.deflection('dy', L/10*i)

			# Calculate the scaled displacement in global coordinates
			DY_plot = append(DY_plot, dy_tot*cos_y*scale_factor, axis=0)

			# Calculate the local z-direction displacement
			dz_tot = model_member.deflection('dz', L/10*i)

			# Calculate the scaled displacement in global coordinates
			DZ_plot = append(DZ_plot, dz_tot*cos_z*scale_factor, axis=0)

		# Calculate the local x-axis displacements at 20 points along the member's length
		DX_plot = empty((0, 3))

		Xi = model_member.i_node.X
		Yi = model_member.i_node.Y
		Zi = model_member.i_node.Z

		for i in range(11):
			# Displacements in local coordinates
			dx_tot = [[Xi, Yi, Zi]] + (L/10*i + model_member.deflection('dx', L/10*i)*scale_factor)*cos_x

			# Magnified displacements in global coordinates
			DX_plot = append(DX_plot, dx_tot, axis=0)

		# Sum the component displacements to obtain overall displacement
		D_plot = DY_plot + DZ_plot + DX_plot

		# <-- taken from pyNite VisDeformedMember: https://github.com/JWock82/PyNite

		# add to results
		for i in range(11):
			# flip y und z
			x = D_plot[i, 0] * 0.01
			y = D_plot[i, 2] * 0.01
			z = D_plot[i, 1] * 0.01

			deflection.append([x,y,z])

		# PyNite's recovered curve can disagree with nodal translations in
		# P-Delta analysis. Correct the entire curve's chord, not just its ends:
		# endpoint-only snapping creates a kink in the last mesh segment.
		nodal_ends = []
		for node in (model_member.i_node, model_member.j_node):
			nodal_ends.append(array([
				(node.X + node.DX["Combo 1"]) * 0.01,
				(node.Z + node.DZ["Combo 1"]) * 0.01,
				(node.Y + node.DY["Combo 1"]) * 0.01,
			]))
		correction_i = nodal_ends[0] - array(deflection[0])
		correction_j = nodal_ends[1] - array(deflection[10])
		for i in range(11):
			ratio = i / 10
			if not model_member.active["Combo 1"]:
				# Inactive members have no active bending solution: draw the
				# straight chord between their displaced connection points.
				point = (1 - ratio) * nodal_ends[0] + ratio * nodal_ends[1]
			else:
				point = array(deflection[i]) + (1 - ratio) * correction_i + ratio * correction_j
			deflection[i] = point.tolist()

		member["deflection"][frame] = deflection
		if "deflection_scale" not in member:
			member["deflection_scale"] = {}
		member["deflection_scale"][frame] = scale_factor

	nodes = model.nodes

	for id in quads:
		quad = quads[id]

		# read results from PyNite
		result = model.quads[id]

		# only take highest value to zero
		shear = result.shear()
		moment = result.moment()
		membrane = result.membrane()

		# from PyNite
		Qx = float(shear[0, 0])
		Qy = float(shear[1, 0])

		Mx = float(moment[0, 0])
		My = float(moment[1, 0])
		Mxy = float(moment[2, 0])

		Sx = float(membrane[0, 0])
		Sy = float(membrane[1, 0])
		Txy = float(membrane[2, 0])

		#print("Qx:", Qx, "Qy:", Qy, "Mx:", Mx, "My:", My, "Mxy:", Mxy, "Sx:", Sx, "Sy:", Sy, "Txy:", Txy)

		# get deflection
		node_ids = quad["vertices_ids_structure"]
		deflection = []
		for i in range(4):
			# deflection only
			x = nodes[str(node_ids[i])].DX["Combo 1"]*0.01
			y = nodes[str(node_ids[i])].DZ["Combo 1"]*0.01
			z = nodes[str(node_ids[i])].DY["Combo 1"]*0.01

			# add deflection to initial position
			initial = quad["initial_positions"][frame][i]
			x += initial[0]
			y += initial[1]
			z += initial[2]

			deflection.append([x,y,z])

		# get average lengthes to calculate force by unit
		initial = quad["initial_positions"][frame]
		v_0 = array(initial[0])
		v_1 = array(initial[1])
		v_2 = array(initial[2])
		v_3 = array(initial[3])

		x_0 = v_1 - v_0 # first edge x
		x_1 = v_3 - v_2 # second edge x
		y_0 = v_2 - v_1 # first edge y
		y_1 = v_3 - v_0 # second edge y

		# as descripted in quad example
		length_x = float((linalg.norm(x_0) + linalg.norm(x_1)) * 0.5 * 100) # to convert into cm
		length_y = float((linalg.norm(y_0) + linalg.norm(y_1)) * 0.5 * 100) # to convert into cm

		# Schnittkräfte in unit-cm

		shear_x = Qx # Querkraft in kN  # für Darstellung
		shear_y = Qy # Querkraft in kN  # für Darstellung

		moment_x = Mx  # Moment in kNcm   # für Darstellung
		moment_y = My  # Moment in kNcm   # für Darstellung
		moment_xy = Mxy  # Drillmoment in kNcm   # für Darstellung

		thickness = quad["thickness"][frame]

		membrane_x = Sx * thickness  # Spannung in kN/cm   # für Darstellung
		membrane_y = Sy * thickness  # Spannung in kN/cm   # für Darstellung
		membrane_xy = Txy * thickness  #  Schubspannung in kN/cm   # für Darstellung

		# die Querschnittswerte sind jetzt auf 1 cm Schalenbreite bezogen
		# area of the section, not the face
		A = thickness * 1 # Dicke in cm² pro cm Schalenbreite

		# J = 1 * (thickness)**3 / 12

		# für buckling
		ir = thickness * 0.28867 # in cm  - Breite kürzt sich weg, es bleibt 1/wurzel aus 12
		# ir = sqrt(J/A) # in cm
		# modulus from the moments of area
		Wy = (thickness**2)/6  # auf 1 cm Schalenbreite

		# PyNite returns membrane stresses in kN/cm². Only the displayed
		# membrane force per unit width above is multiplied by thickness.
		s_x_1, s_x_2 = Sx - moment_x/Wy, Sx + moment_x/Wy
		s_y_1, s_y_2 = Sy - moment_y/Wy, Sy + moment_y/Wy
		T_xy_1, T_xy_2 = Txy - moment_xy/Wy, Txy + moment_xy/Wy

		# Principal stresses and directions measured from the local i-j axis.
		# Keep the signed stress with greatest magnitude first on each face.
		principal = []
		for sx, sy, tau in ((s_x_1, s_y_1, T_xy_1), (s_x_2, s_y_2, T_xy_2)):
			mean = (sx + sy) / 2
			radius = hypot((sx - sy) / 2, tau)
			high, low = mean + radius, mean - radius
			angle = degrees(atan2(2 * tau, sx - sy)) / 2 if radius else 0.0
			if abs(low) > abs(high):
				high, low = low, high
				angle += 90
			principal.append((high, low, angle % 180))
		(s_1_1, s_2_1, alpha_1), (s_1_2, s_2_2, alpha_2) = principal

		# Vergleichsspannung an den beiden Oberflächen 1 und 2
		sigmav1 = sqrt(s_x_1**2 + s_y_1**2 - s_x_1*s_y_1 + 3*T_xy_1**2)
		sigmav2 = sqrt(s_x_2**2 + s_y_2**2 - s_x_2*s_y_2 + 3*T_xy_2**2)

		# der größere Wert wird für die weitere Optimierung verwendet
		if sigmav2 > sigmav1:
			sigmav = sigmav2
		else:
			sigmav = sigmav1

		# Keep both compression directions. A tensile second axis must not
		# erase the first one. Ignore round-off near zero in membrane stresses.
		slenderness = [length * 5 / ir for stress, length in ((Sx, length_x), (Sy, length_y))
					   if stress < -1e-12]
		quad["lamda"][frame] = max(slenderness, default=None)
		limit = min((_buckling_limit(quad, value) for value in slenderness),
					default=quad["acceptable_sigma"])
		quad["acceptable_sigma_buckling"][frame] = limit
		utilization = sigmav / min(limit, quad["acceptable_sigmav"])
		overstress = any(value > 250 for value in slenderness) or utilization > STRESS_TOLERANCE

		# vorerst noch weglassen
		# Einführung in die Technische Mechanik - Festigkeitslehre, H.Balke, Springer 2010
		# Berechnung der strain_energy für Normalkraft
		# normalkraft_energie = (long_stress**2)*(length_x)/(2*quad["E"]*A)

		# Berechnung der strain_energy für Moment
		# moment_hq = moment_x**2+moment_y**2
		# moment_energie = (moment_hq * length_x) / (quad["E"] * Wy * thickness)

		# Summe von Normalkraft und Moment-Verzerrunsenergie
		# strain_energy = normalkraft_energie + moment_energie

		# save to dict
		quad["shear_x"][frame] = shear_x
		quad["shear_y"][frame] = shear_y

		quad["moment_x"][frame] = moment_x
		quad["moment_y"][frame] = moment_y
		quad["moment_xy"][frame] = moment_xy

		quad["membrane_x"][frame] = membrane_x
		quad["membrane_y"][frame] = membrane_y
		quad["membrane_xy"][frame] = membrane_xy

		quad["length_x"][frame] = length_x
		quad["length_y"][frame] = length_y

		quad["deflection"][frame] = deflection
		if "deflection_scale" not in quad:
			quad["deflection_scale"] = {}
		quad["deflection_scale"][frame] = 1.0

		quad["ir"][frame] = ir
		quad["A"][frame] = A
		#quad["J"][frame] = J
		quad["Wy"][frame] = Wy
		#quad["moment_h"][frame] = moment_h
		#quad["long_stress"][frame] = long_stress
		#quad["shear_h"][frame] = shear_h
		#quad["tau_shear"][frame] = tau_shear
		quad["sigmav"][frame] = sigmav
		#quad["sigma"][frame] = quad["long_stress"][frame]

		quad["s_x_1"][frame] = s_x_1
		quad["s_x_2"][frame] = s_x_2
		quad["s_y_1"][frame] = s_y_1
		quad["s_y_2"][frame] = s_y_2
		quad["T_xy_1"][frame] = T_xy_1
		quad["T_xy_2"][frame] = T_xy_2

		quad["s_1_1"][frame] = s_1_1
		quad["s_2_1"][frame] = s_2_1
		quad["s_1_2"][frame] = s_1_2
		quad["s_2_2"][frame] = s_2_2

		quad["alpha_1"][frame] = alpha_1
		quad["alpha_2"][frame] = alpha_2

		quad["overstress"][frame] = overstress
		quad["utilization"][frame] = utilization

		#quad["strain_energy"][frame] = strain_energy
		#quad["normal_energy"][frame] = normalkraft_energie
		#quad["moment_energy"][frame] = moment_energie

	# get duration
	text = calculation_type + " involvement for frame " + str(frame) + " done"
	text +=  basics.timer.stop()
	basics.print_data(text)

	# Check the fresh solve, not the utilization copied from the previous frame.
	critical = [int(idx) for idx, member in members.items()
				if member["profile_type"] == "large_steel_hollow"
				and max(member["height"][frame], member["width"][frame]) >= material.MAX_SECTION_SIZE - 1e-6
				and (member["overstress"][frame] or member["utilization"][frame] > 1)]
	if critical:
		data["frames"][frame]["lsh_at_limit"] = critical
		basics.print_data(f"Warning: frame {frame}, steel hollow members overloaded at {material.MAX_SECTION_SIZE:g} cm: {critical}")

	data["done"][str(frame)] = True

	# set frame for viz
	bpy.context.scene.frame_current = int(frame)
	bpy.context.view_layer.update()


# Only the basis (frame 0) is solved before the objective can be validated.
# Keep the other frames in place until the new reference is accepted.
_basis_backup = None
_SECTION_FIELDS = {"members": ("height", "width", "wall_thickness", "profile", "angle"),
				   "quads": ("thickness",)}


def start_shape_optimization(data):
	global _basis_backup
	scene = bpy.context.scene
	if not basics.validate_run(scene):
		return False
	shape_keys = data["structure"].data.shape_keys
	if not shape_keys or len(shape_keys.key_blocks) < 2:
		basics.popup(lines=["Add a shape key in addition to the basis before optimizing."])
		return False
	if not basics.fitness_weights(scene.phaenotyp, data):
		basics.popup(lines=["Choose a fitness criterion available for this model.",
							"Geometrical mode uses geometry and assigned mass only."
							if scene.phaenotyp.calculation_type == "geometrical" else "Strain energy requires members."])
		return False
	basics.invalidate_legacy_results(data)
	metadata = {key: data[key].to_dict() for key in ("individuals", "environment", "done", "frames")}
	previous = {}
	for kind in _SECTION_FIELDS:
		for key, element in data[kind].items():
			values = {}
			for field, frames in element.items():
				if not hasattr(frames, "get") or "0" not in frames:
					continue
				value = frames["0"]
				# Detach Blender arrays (including nested position vectors).
				if hasattr(value, "to_list"):
					value = value.to_list()
				elif isinstance(value, list):
					value = [list(row) for row in value]
				values[field] = value
			previous[kind, key] = values
	keys = shape_keys.key_blocks
	_basis_backup = (scene, scene.frame_start, scene.frame_end, scene.frame_current,
					 [k.value for k in keys[1:]], metadata, previous)
	for key in metadata:
		data[key] = {}
	for kind, fields in _SECTION_FIELDS.items():
		for element in data[kind].values():
			for field in fields:
				if "0" in element[field]:
					del element[field]["0"]
	return True


def restore_previous_search():
	"""Roll back a rejected or interrupted basis without copying full result histories."""
	global _basis_backup
	if _basis_backup is None:
		return
	scene, start, end, frame, chromosome, metadata, previous = _basis_backup
	_basis_backup = None
	if scene not in bpy.data.scenes[:] or not scene.get("<Phaenotyp>"):
		return
	data = scene["<Phaenotyp>"]
	for key, value in metadata.items():
		data[key] = value
	for (kind, key), values in previous.items():
		for field, frames in data[kind][key].items():
			if field in values:
				frames["0"] = values[field]
			elif hasattr(frames, "get") and "0" in frames:
				del frames["0"]
	scene.frame_start, scene.frame_end, scene.frame_current = start, end, frame
	keys = data["structure"].data.shape_keys
	if keys and len(keys.key_blocks) == len(chromosome) + 1:
		geometry.set_shape_keys(keys.key_blocks, chromosome)
	bpy.context.view_layer.update()
	if scene == bpy.context.scene and basics.frame_done(data, frame):
		geometry.update_geometry_post()


def _solve_batch():
	# The queue is built before preparation starts. Detach only when this
	# batch is complete. Earlier results already live in the scene by frame.
	models, basics.models = basics.models, {}
	basics.feas = {}
	run_mp(models)


def calculate_frames(start, end):
	if bpy.context.scene.phaenotyp.calculation_type == "geometrical":
		# Commit edits so the evaluated mesh includes the current shape keys.
		if bpy.context.mode == "EDIT_MESH":
			bpy.ops.object.mode_set(mode="OBJECT")
		for frame in range(start, end):
			basics.jobs.append([evaluate_geometry, frame])
		return

	if not bpy.data.filepath:
		basics.popup(lines=["Please save the Blender file before running a calculation."])
		return
	for frame in range(start, end):
		basics.jobs.append([prepare_fea_pn, frame])
	basics.jobs.append([_solve_batch])
	for frame in range(start, end):
		basics.jobs.append([interweave_results_pn, frame])


def optimize_members_rotation():
	"""Align the stiff axis with the largest resultant bending moment."""
	scene = bpy.context.scene
	frame = str(scene.frame_current)
	for member in scene["<Phaenotyp>"]["members"].values():
		if member["orientation"] != "optimize":
			continue
		iy, iz = member["Iy"][frame], member["Iz"][frame]
		if iy == iz:
			continue
		# Both components must come from the same station. They are local
		# to the previously solved orientation, so apply a relative rotation.
		pairs = zip(member["moment_y"][frame], member["moment_z"][frame])
		my, mz = max(pairs, key=lambda pair: pair[0]**2 + pair[1]**2)
		if my*my + mz*mz < 1e-18:
			continue
		delta = degrees(atan2(mz, my)) + (90 if iz > iy else 0)
		angle = (member["angle"][frame] + delta) % 180
		member["angle"][frame] = 0.0 if min(angle, 180-angle) < 1e-8 else angle

def _section_scale(element, frame, exponent=1/3):
	"""Grow a warned section even when its stress utilization alone would not."""
	utilization = abs(element["utilization"][frame])
	if element["overstress"][frame] and utilization <= 1:
		return 1.1
	return utilization ** exponent


def utilization_members_pipes():
	scene = bpy.context.scene
	frame = str(scene.frame_current)
	for member in scene["<Phaenotyp>"]["members"].values():
		profile_type = member["profile_type"]
		if profile_type not in ("round_hollow", "round_solid"):
			continue
		height = member["height"][frame]
		minimum = material.MIN_SECTION_SIZE
		if profile_type == "round_hollow":
			wall = member["wall_thickness"][frame]
			minimum = max(minimum, height * material.MIN_SECTION_SIZE / wall)
		diameter = min(material.MAX_SECTION_SIZE, max(minimum, height * _section_scale(member, frame)))
		member["height"][frame] = member["width"][frame] = diameter
		if profile_type == "round_hollow":
			member["wall_thickness"][frame] = wall * (diameter / height)


def utilization_members_rect():
	"""Scale rectangular sections proportionally within the input limits."""
	scene = bpy.context.scene
	frame = str(scene.frame_current)
	for member in scene["<Phaenotyp>"]["members"].values():
		profile_type = member["profile_type"]
		if profile_type not in ("rect_solid", "rect_hollow"):
			continue
		height = member["height"][frame]
		width = member["width"][frame]
		scale = max(_section_scale(member, frame), material.MIN_SECTION_SIZE / min(height, width))
		if profile_type == "rect_hollow":
			wall = member["wall_thickness"][frame]
			scale = max(scale, material.MIN_SECTION_SIZE / wall)
		scale = min(scale, material.MAX_SECTION_SIZE / max(height, width))
		member["height"][frame] = height * scale
		member["width"][frame] = width * scale
		if profile_type == "rect_hollow":
			member["wall_thickness"][frame] = wall * scale


def utilization_members_large_steel_hollow():
	"""Scale large steel hollow sections by utilization within the limits in cm."""
	scene = bpy.context.scene
	frame = str(scene.frame_current)
	for member in scene["<Phaenotyp>"]["members"].values():
		if member["profile_type"] != "large_steel_hollow":
			continue

		height = member["height"][frame]
		width = member["width"][frame]
		wall = member["wall_thickness"][frame]
		# Limit the common scale to preserve proportions at the upper bound.
		scale = min(_section_scale(member, frame),
					material.MAX_SECTION_SIZE / max(height, width))
		member["height"][frame] = max(material.LSH_MIN_HEIGHT, height * scale)
		member["width"][frame] = max(material.LSH_MIN_WIDTH, width * scale)
		member["wall_thickness"][frame] = max(material.LSH_MIN_WALL, wall * scale)

def utilization_members_profiles():
	'''
	Is adapting the diameters of members step by step.
	The reduction is based on the utilization of the elements.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	data = scene["<Phaenotyp>"]
	members = data["members"]
	frame = bpy.context.scene.frame_current
	
	critical_members = []
	
	for id, member in members.items():
		profile_type = member["profile_type"]
		if profile_type in ["standard_profile"]:
			ang = member["utilization"][str(frame)]
			faktor_d = (abs(ang))**(1/2)
			# neue Trägerhöhe:
			#member["height"][str(frame)] = member["height"][str(frame)] * faktor_d
			target_height = member["height"][str(frame)] * faktor_d
			# neue Trägerbreite:
			#iyr=0.0014*height**2+0.2791*height-35.215 # Zusammenhang Iy/A in Abhängigkeit der Trägerhöhe laut Profiltabellen

			# fragt nach IPE, HEA, ...
			current_profile = member["profile"][str(frame)]
			current_type = current_profile.split("_")[0]

			# größer
			new_profile = None
			for p_t in material.profiles:
				if current_type in p_t[0]:
					if p_t[2]*0.1 > target_height:
						new_profile = p_t[0]
						break
			
			# inform user if not available
			if new_profile == None:
				critical_members.append(id)
			
			# set new profile
			else:
				member["profile"][str(frame)] = new_profile
			
			print(f"member {id}", new_profile, current_type, current_profile, target_height, member["height"][str(frame)])
	
	if len(critical_members) > 0:
		text = [f"Critical members are:{critical_members}. Run again to optimize again / consider to adapt the shape or change the profile type."]
		basics.popup(lines = text)

def _quad_inputs_ready(quads, frame, fields):
	"""Check the entire frame before changing any thicknesses."""
	for quad_id, quad in quads.items():
		for field in fields:
			value = quad.get(field, {}).get(str(frame))
			if value is None or not isfinite(value) or (field == "thickness" and value <= 0):
				basics.jobs.clear()
				basics.popup(lines=[
					f"Quad {quad_id} has missing or invalid {field} for frame {frame}.",
					"Recalculate this frame before optimizing."])
				return False
	return True

def optimize_quad_thickness(result, frame):
	scene = bpy.context.scene
	scene.frame_current = frame
	data = scene["<Phaenotyp>"]
	quads = data["quads"]
	frame = str(scene.frame_current)
	fields = ("thickness", "overstress") if result == "overstress" else ("thickness", "overstress", "utilization")
	if not _quad_inputs_ready(quads, frame, fields):
		return False

	data["done"][frame] = False
	for quad in quads.values():
		if result == "overstress":
			factor = 1.1 if quad["overstress"][frame] else 0.9
		else:
			factor = _section_scale(quad, frame)
		target = quad["thickness"][frame] * factor
		quad["thickness"][frame] = min(material.MAX_QUAD_THICKNESS, max(material.MIN_QUAD_THICKNESS, target))
	return True

def decimate_topology():
	'''
	Is creating a vertex-group with the utilization of each member.
	This vertex-group is used with a decimation modifiere to remove
	the elements with less load by given factor in the modifiers tab.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	data = scene["<Phaenotyp>"]
	members = data["members"]
	obj = data["structure"] # applied to structure
	frame = bpy.context.scene.frame_current

	obj.hide_set(False)
	bpy.context.view_layer.objects.active = obj
	bpy.ops.object.mode_set(mode = 'OBJECT')

	# create vertex-group if not existing
	decimate_group = obj.vertex_groups.get("<Phaenotyp>decimate")
	if not decimate_group:
		decimate_group = obj.vertex_groups.new(name="<Phaenotyp>decimate")

	# create factor-list
	weights = []
	for vertex in obj.data.vertices:
		weights.append([])

	# create factors for nodes from members
	for id, member in members.items():
		factor = member["utilization"][str(frame)]
		# first node
		vertex_0_id = member["vertex_0_id"]
		weights[vertex_0_id].append(factor)

		# second node
		vertex_1_id = member["vertex_1_id"]
		weights[vertex_1_id].append(factor)

	# sum up forces of each node and get highest value
	sums = []
	highest_sum = 0
	for id, weights_per_node in enumerate(weights):
		sum = 0
		if len(weights_per_node) > 0:
			for weight in weights_per_node:
				sum = sum + weight
				if sum > highest_sum:
					highest_sum = sum

		sums.append(sum)

	for id, sum in enumerate(sums):
		weight = 1 / highest_sum * sum
		decimate_group.add([id], weight, 'REPLACE')

	# delete modifiere if existing
	try:
		bpy.ops.object.modifier_remove(modifier="<Phaenotyp>decimate")
	except Exception:
		basics.log_exception("decimate modifier remove failed")

	# create decimate modifiere
	mod = obj.modifiers.new("<Phaenotyp>decimate", "DECIMATE")
	mod.ratio = 0.4
	mod.vertex_group = "<Phaenotyp>decimate"

	# select and switch to wireframe to see the edges
	bpy.context.view_layer.objects.active = obj
	basics.view_wireframe()

def decimate_topology_apply():
	'''
	Reset the modifiere to avoid that the user
	is workin gwith the decimated structure.
	'''
	scene = bpy.context.scene
	phaenotyp = scene.phaenotyp
	data = scene["<Phaenotyp>"]
	members = data["members"]
	obj = data["structure"] # applied to structure
	frame = bpy.context.scene.frame_current

	obj.hide_set(False)
	bpy.context.view_layer.objects.active = obj
	bpy.ops.object.mode_set(mode = 'OBJECT')

	structure = data.get("structure")
	mod_name = "<Phaenotyp>decimate"
	mod = structure.modifiers[mod_name]

	# set structure to active
	bpy.context.view_layer.objects.active = structure
	obj.select_set(True)

	# go to object-mode
	bpy.ops.object.mode_set(mode='OBJECT')

	# apply modifiere
	bpy.ops.object.modifier_apply(modifier=mod_name)

def copy_d_t_from_prev(frame):
	scene = bpy.context.scene
	data = scene["<Phaenotyp>"]
	quads = data["quads"]
	members = data["members"]

	# Copy a consistent snapshot, but keep the destination out of reports
	# until the solver has calculated results for the new dimensions.
	quad_fields = ("thickness", "overstress", "utilization")
	if not _quad_inputs_ready(quads, frame-1, quad_fields):
		return
	data["done"][str(frame)] = False

	# copy previous frame to current
	for id, member in members.items():
		member["height"][str(frame)] = member["height"][str(frame-1)]
		member["width"][str(frame)] = member["width"][str(frame-1)]
		member["wall_thickness"][str(frame)] = member["wall_thickness"][str(frame-1)]
		member["profile"][str(frame)] = member["profile"][str(frame-1)]

		member["overstress"][str(frame)] = member["overstress"][str(frame-1)]
		member["utilization"][str(frame)] = member["utilization"][str(frame-1)]
		member["max_long_stress"][str(frame)] = member["max_long_stress"][str(frame-1)]
		member["acceptable_sigma_buckling"][str(frame)] = member["acceptable_sigma_buckling"][str(frame-1)]
		
		member["angle"][str(frame)] = member["angle"][str(frame-1)]
		if member["orientation"] == "optimize":
			for field in ("moment_y", "moment_z", "Iy", "Iz"):
				member[field][str(frame)] = member[field][str(frame-1)]

	for id, quad in quads.items():
		for field in quad_fields:
			quad[field][str(frame)] = quad[field][str(frame-1)]

def optimize_member_sections(opt_type, frame):
	"""Invalidate the old solve as soon as manual or batch optimization starts."""
	scene = bpy.context.scene
	scene.frame_current = frame
	scene["<Phaenotyp>"]["done"][str(frame)] = False
	optimize_members_rotation()
	optimizers = {
		"pipes": utilization_members_pipes,
		"rect": utilization_members_rect,
		"profiles": utilization_members_profiles,
		"lsh": utilization_members_large_steel_hollow,
	}
	if opt_type == "all":
		for optimize in optimizers.values():
			optimize()
	elif opt_type != "none":
		optimizers[opt_type]()

def sectional_optimization(frame):
	"""Optimize a prepared frame before the next solve."""
	phaenotyp = bpy.context.scene.phaenotyp

	# update scene
	bpy.context.scene.frame_current = frame
	bpy.context.view_layer.update()

	if phaenotyp.optimization_quads == "approximate" and not optimize_quad_thickness("overstress", frame):
		return
	if phaenotyp.optimization_quads == "utilization" and not optimize_quad_thickness("utilization", frame):
		return

	optimize_member_sections(phaenotyp.optimization_pn, frame)

	text = "sectional_optimization for " + str(frame) + " done"
	basics.print_data(text)

def set_basis_fitness():
	global _basis_backup
	scene = bpy.context.scene
	data = scene["<Phaenotyp>"]
	basis = data["individuals"]["0"]["fitness"]
	if not basics.fitness_weights(scene.phaenotyp, data, basis):
		basics.jobs.clear()
		restore_previous_search()
		basics.popup(lines=["All selected fitness criteria are zero on the basis model.",
							"Choose a criterion with a nonzero reference value."])
		return
	if _basis_backup is not None:
		# Later candidates must start with the assigned section, not old sizes.
		for kind, fields in _SECTION_FIELDS.items():
			for element in data[kind].values():
				for field in fields:
					element[field] = {"0": element[field]["0"]}
		_basis_backup = None
		data["results"] = {}
	basis["weighted"] = 1.0


def _mean_deflection(elements, frame, reverse=False):
	"""Mean displacement magnitude in metres at the stored sampling points."""
	total = 0.0
	for element in elements.values():
		initial = array(element["initial_positions"][frame])
		# Member samples start at the j-node, recovered curves at the i-node.
		if reverse:
			initial = initial[::-1]
		delta = array(element["deflection"][frame]) - initial
		total += float(linalg.norm(delta, axis=1).mean())
	return basics.avoid_div_zero(total, len(elements))


def calculate_fitness(frame):
	scene = bpy.context.scene
	data = scene["<Phaenotyp>"]
	members, quads = data["members"], data["quads"]
	scene.frame_current = frame
	key = str(frame)
	result = data["frames"][key]
	individuals = data["individuals"]
	fitness = individuals[key]["fitness"]
	fitness.clear()
	if result.get("geometrical"):
		for field in basics.GEOMETRY_FIELDS:
			if field in result:
				fitness[field] = result[field]
	else:
		for field in basics.COMMON_FITNESS_FIELDS:
			fitness[field] = result[field]
		fitness["deflection_members"] = _mean_deflection(members, key, reverse=True)
		fitness["deflection_quads"] = _mean_deflection(quads, key)
		fitness["average_sigma_members"] = basics.avoid_div_zero(
			sum(abs(m["max_sigma"][key]) for m in members.values()), len(members))
		fitness["average_sigmav_quads"] = basics.avoid_div_zero(
			sum(abs(q["sigmav"][key]) for q in quads.values()), len(quads))
		fitness["average_strain_energy"] = basics.avoid_div_zero(
			sum(max(map(abs, m["strain_energy"][key])) for m in members.values()), len(members))

	if frame != 0:
		p = scene.phaenotyp
		basis = individuals["0"]["fitness"]
		weights = basics.fitness_weights(p, data, basis)
		if not weights:
			basics.jobs.clear()
			basics.popup(lines=["No usable fitness criterion. Check your weights and basis model."])
			return
		weighted = 0.0
		for field, weight in weights.items():
			ratio = fitness[field] / basis[field]
			if getattr(p, "fitness_" + field + "_invert", False):
				# A zero value cannot be a better result when maximizing.
				ratio = 1.0 / max(ratio, 1e-12)
			weighted += weight * ratio
		fitness["weighted"] = weighted / sum(weights.values())

	result["fitness_current"] = True
	basics.print_data("calculate fitness for frame " + key + " done")
