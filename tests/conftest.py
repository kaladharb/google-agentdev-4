# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
from unittest.mock import MagicMock
import google.auth

# Mock google.auth.default to return dummy credentials and project ID
# this prevents GoogleAuthError during test collection/execution in environments without GCP auth
credentials_mock = MagicMock()
google.auth.default = MagicMock(return_value=(credentials_mock, "dummy-project-id"))

# Mock google.cloud.logging.Client to avoid 403 Permission Denied errors during test execution
# when trying to log feedback
import google.cloud.logging
mock_logging_client = MagicMock()
google.cloud.logging.Client = MagicMock(return_value=mock_logging_client)

# Set dummy Google Cloud environment variables for integration/unit tests
os.environ["GOOGLE_CLOUD_PROJECT"] = "dummy-project-id"
os.environ["GOOGLE_CLOUD_LOCATION"] = "global"
os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "True"
