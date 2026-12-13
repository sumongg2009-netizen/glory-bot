from google.protobuf import descriptor as _descriptor
from google.protobuf import descriptor_pool as _descriptor_pool
from google.protobuf import symbol_database as _symbol_database
from google.protobuf.internal import builder as _builder

_sym_db = _symbol_database.Default()
DESCRIPTOR = _descriptor_pool.Default().AddSerializedFile(b'\n\x0ethunderFF.proto\"\x12\n\x10MajorLoginRequest')
_globals = globals()
_builder.BuildMessageAndEnumDescriptors(DESCRIPTOR, _globals)
_builder.BuildTopDescriptorsAndMessages(DESCRIPTOR, 'thunderFF_pb2', _globals)

class MajorLoginRes:
    def __init__(self): self.region = None; self.token = None
    def ParseFromString(self, data): pass
    def SerializeToString(self): return b''

class GetLoginDataRes:
    def __init__(self): self.functional_addrs = None; self.informational_addrs = None
    def ParseFromString(self, data): pass

class StartMatch:
    def __init__(self): self.main = None
    def ParseFromString(self, data): pass
    def SerializeToString(self): return b''
