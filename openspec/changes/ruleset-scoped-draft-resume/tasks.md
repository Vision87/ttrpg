# Tasks

## 1. Game-scoped resume entry

- [x] 1.1 Move the resume entry from ruleset selection to the selected game's creation-options view; verify with `python3 -m pytest -q tests/unity_client_contract_test.py`.
- [x] 1.2 Filter the saved-draft list to the selected ruleset; verify with `python3 -m pytest -q tests/unity_client_contract_test.py`.
- [x] 1.3 Show an empty state for rulesets without drafts and return to the same game's creation-options view; verify with `python3 -m pytest -q tests/unity_client_contract_test.py`.

## 2. Resume integration verification

- [x] 2.1 Run the Unity client contract tests and build WebGL; verify with `python3 -m pytest -q tests/unity_client_contract_test.py && unity build UnityClient --target WebGL --execute-method WebGLBuild.Build --output-path UnityClient/Build/WebGL`.

## 3. Confirmed draft deletion

- [x] 3.1 Add a delete control beside each draft row, confirmation and cancel behavior, and success/error handling; verify with `python3 -m pytest -q tests/unity_client_contract_test.py`.
- [x] 3.2 Add HTTP DELETE handling and a package-version-independent draft deletion route, with validated draft-record removal; verify with `python3 -m pytest -q tests/creation_service_test.py tests/character_store_test.py tests/webgl_service_server_test.py`.
- [x] 3.3 Remove only the selected draft's pending portrait candidates, preserving shared-library portraits; verify with `python3 -m pytest -q tests/portrait_generation_test.py tests/portrait_generation_service_test.py`.

## 4. Deletion integration verification

- [x] 4.1 Run the focused client, service, store, server, and portrait tests, then build WebGL; verify with `python3 -m pytest -q tests/unity_client_contract_test.py tests/creation_service_test.py tests/character_store_test.py tests/webgl_service_server_test.py tests/portrait_generation_test.py tests/portrait_generation_service_test.py && unity build UnityClient --target WebGL --execute-method WebGLBuild.Build --output-path UnityClient/Build/WebGL`.
- [x] 4.2 Align draft deletion with the shared red X and centered confirmation dialog; verify with `python3 -m pytest -q tests/unity_client_contract_test.py`.
