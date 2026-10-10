import sys
from pathlib import Path

# Put the fixture src/ on sys.path so the unpickler can natively import 'model'
sys.path.insert(0, '/pickleball/analyze/tests/simple-inheritance/src')

# Point sys.path to enforcer and load it
sys.path.insert(0, '/pickleball/enforce')
import enforce

enforce.POLICY_PATH = '/pickleball/my-policies'

# Load the model
with open('/pickleball/analyze/tests/simple-inheritance/src/model.pkl', 'rb') as fd:
    enforce.load(fd)

print("Successfully loaded model using the enforcer!")
