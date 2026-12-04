"""Map bundled PyNite classes between Blender's package and standalone workers.

Only use for Phänotyp's own calculation files, never for untrusted pickle files.
No global module aliases or search-path changes are needed in Blender.
"""

import pickle


class ModelUnpickler(pickle.Unpickler):
    def __init__(self, stream, pynite_package):
        super().__init__(stream)
        self.pynite_package = pynite_package

    def find_class(self, module, name):
        if module == "Pynite" or module.endswith(".Pynite"):
            module = self.pynite_package
        elif module.startswith("Pynite."):
            module = self.pynite_package + module[len("Pynite"):]
        elif ".Pynite." in module:
            module = self.pynite_package + "." + module.split(".Pynite.", 1)[1]
        return super().find_class(module, name)


def load_models(stream, pynite_package):
    return ModelUnpickler(stream, pynite_package).load()
