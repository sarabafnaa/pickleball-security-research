import sys
from pathlib import Path

# Provide mock 'model' module so pickle doesn't fail on missing classes
class MockSGD: pass
class MockSpecializedTensor: pass
class MockBaz: pass
class MockSpecializedModel: pass
def mock_create_tensor(*args): return MockSpecializedTensor()
mock_create_tensor.__module__ = 'model'
mock_create_tensor.__name__ = 'create_tensor'

import sys
import types
model_mod = types.ModuleType('model')
model_mod.SGD = MockSGD
model_mod.SpecializedTensor = MockSpecializedTensor
model_mod.Baz = MockBaz
model_mod.SpecializedModel = MockSpecializedModel
model_mod.create_tensor = mock_create_tensor
sys.modules['model'] = model_mod

# Point sys.path to enforcer and load it
sys.path.insert(0, '/pickleball/enforce')
import enforce

enforce.POLICY_PATH = '/pickleball/my-policies'

# Load the model
with open('/pickleball/analyze/tests/simple-inheritance/src/model.pkl', 'rb') as fd:
    enforce.load(fd)

print("Successfully loaded model using the enforcer!")
