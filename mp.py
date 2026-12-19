# coding-utf8
from multiprocessing import Manager, cpu_count, Pool

import sys
from time import time
from datetime import timedelta

# Blender uses isolated Python (-I). Restore only these worker import paths.
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if len(sys.argv) > 4:
	sys.path.insert(0, sys.argv[4])
from Pynite import FEModel3D
from model_io import load_models

import pickle

def print_data(text):
	"""
	Print data for debugging
	:param text: Needs a text as string (Do not pass as list)
	"""
	print("Phaenotyp |", text)

# get arguments
directory_blend = sys.argv[1]
path_import = directory_blend + "/Phaenotyp-export_mp.p"
scipy_available = sys.argv[2]
calculation_type = sys.argv[3]
if calculation_type not in {"first_order", "first_order_linear", "second_order"}:
	raise ValueError("Unsupported calculation type: " + calculation_type)

# start timer
start_time = time()

def worker_scipy_available(requested):
	"""Check the interpreter that actually solves the model, including spawned workers."""
	if requested != "True":
		return "False"
	try:
		from scipy.sparse.linalg import spsolve
	except ImportError as exc:
		print("Phaenotyp | SciPy unavailable in worker; using dense NumPy solver: %s" % exc,
			file=sys.stderr, flush=True)
		return "False"
	return "True"


def import_models():
	# get models stored as dict with frame as key
	file = open(path_import, 'rb')
	imported_models = load_models(file, "Pynite")
	file.close()

	return imported_models

# run one single fea and save result into feas (multiprocessing manager dict)
def run_fea_pn(scipy_available, calculation_type, feas, model, frame):
	# the variables model, and frame are passed to mp
	# this variables can not be returned with multiprocessing
	# instead of this a dict with multiprocessing.Manager is created
	# the dict feas stores one anlysis for each frame
	# the dict fea is created temporarily in run_fea and is wirrten to feas
	# analyze the model
	
	# start time
	start_time = time()
	
	scipy_available = worker_scipy_available(scipy_available)
	if scipy_available == "True":
		if calculation_type == "first_order":
			model.analyze(check_statics=False, sparse=True)

		elif calculation_type == "first_order_linear":
			model.analyze_linear(check_statics=False, sparse=True)

		else:
			model.analyze_PDelta(check_stability=False, sparse=True)

	if scipy_available == "False":
		if calculation_type == "first_order":
			model.analyze(check_statics=False, sparse=False)

		elif calculation_type == "first_order_linear":
			model.analyze_linear(check_statics=False, sparse=False)

		else:
			model.analyze_PDelta(check_stability=False, sparse=False)

	feas[str(frame)] = model

	# get duration
	elapsed = time() - start_time
	text = calculation_type + " calculation for frame " + str(frame) + " done"
	text +=  " | " + str(timedelta(seconds=elapsed))
	print_data(text)
	sys.stdout.flush()


def mp_pool():
	global scipy_available

	manager = Manager() # needed for mp
	feas = manager.dict() # is saving all calculations by frame

	cores = min(cpu_count(), max(1, len(imported_models)))
	'''
	text = "rendering with " + str(cores) + " cores."
	print_data(text)
	'''

	pool = Pool(processes=cores)
	results = []

	# for PyNite
	for frame, model in imported_models.items():
		results.append(pool.apply_async(run_fea_pn, args=(scipy_available, calculation_type, feas, model, frame,)))

	pool.close()
	try:
		for result in results:
			result.get()
	except Exception:
		pool.terminate()
		raise
	finally:
		pool.join()

	return feas

def export_models():
	# export back to blender
	path_export = directory_blend + "/Phaenotyp-return_mp.p"
	file = open(path_export, 'wb')
	pickle.dump(dict(feas), file) # use dict() to convert mp_dict to dict
	file.close()

if __name__ == "__main__":
	imported_models = import_models()
	feas = mp_pool()
	export_models()
	# give feedback to user
	end_time = time()

	# print only frames to make progress.http work correctly
	'''
	elapsed_time = end_time - start_time
	text = "time elapsed: " + str(elapsed_time) + " s"
	print_data(text)
	'''

	# exit
	sys.exit()
