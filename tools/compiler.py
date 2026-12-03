import os
import sys
import glob
import yaml
import json
import hashlib
import requests
import subprocess
import datetime
import re
import ssl
from jsonschema import validate
import base64
import semver

# --- Configuration Loader ---

def load_project_config(full_config=False):
    """Loads the main project.yaml configuration file."""
    try:
        with open('project.yaml', 'r') as f:
            config = yaml.safe_load(f)
            return config if full_config else config['compiler_settings']
    except (IOError, KeyError, TypeError) as e:
        print(f"[FATAL] Could not load or parse compiler settings from project.yaml: {e}")
        sys.exit(1)

CONFIG = load_project_config()

# --- Helper Functions ---


def load_yaml(path):
    """Loads a YAML file."""
    with open(path, 'r') as f:
        return yaml.safe_load(f)


def write_yaml(path, data):
    """Writes data to a YAML file."""
    with open(path, 'w') as f:
        yaml.dump(data, f, sort_keys=False, indent=2)


def to_canonical_json(data):
    """Converts a Python object to a canonical (sorted, no whitespace)
    JSON string."""
    return json.dumps(data, sort_keys=True, separators=(',', ':')).encode(
        'utf-8')


def get_sha256_hex(data_bytes):
    """Calculates the SHA256 hash and returns it as a hex digest."""
    return hashlib.sha256(data_bytes).hexdigest()


def get_sha256_b64(data_bytes):
    """Calculates the SHA256 hash and returns it as a base64 encoded string."""
    return base64.b64encode(hashlib.sha256(data_bytes).digest()).decode('utf-8')


DEV_VERSION_RE = re.compile(r'^v\d+\.\d+(\.\d+)?\.dev$')


def _inject_version(obj, version_str):
    """Recursively replaces any dev placeholder version with the release version.

    Matched by pattern, not against the literal 'v0.0.dev'. The literal check
    became silently wrong the moment an atom moved off v0.0: shape.yaml and
    role.yaml are v0.1.dev, and a literal comparison would have carried '.dev'
    into a signed release bundle while every other file carried the real
    version. Any vX.Y[.Z].dev is a placeholder.
    """
    if isinstance(obj, dict):
        return {k: _inject_version(v, version_str) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_inject_version(item, version_str) for item in obj]
    if isinstance(obj, str) and DEV_VERSION_RE.match(obj):
        return version_str
    return obj


RELEASE_ENVELOPE_VERSION = 3


def _release_hash_payload(bundle, envelope_version):
    """What build_hash covers, per envelope version.

    v1 — {createdBy, releasedBy, specs, validity}. Everything else in the
         bundle was unsigned: kind, version and timestamp could be rewritten
         at will and verification still succeeded. Demonstrated: a bundle
         relabelled 0.1.5 -> 9.9.9 with a 2099 timestamp verified clean.

    v2 — the WHOLE bundle except the two members that cannot be inside their
         own signature: release.sign, and the counter-signature block that is
         applied afterwards by a different authority. Enumerating fields is
         how v1 went wrong; excluding two and covering the rest cannot leave
         a new field accidentally unsigned.

    v3 — the same rule as v2. What v3 adds is not in the signature mechanism but
         in the bundle: `artifacts` (a digest of every released file) and a
         mandatory `provenance.source_commit` are members of the bundle, so the
         v2 rule already covers them. The new number tells a verifier that the
         record means to meet docs/en/RELEASE-RECORD-CONTRACT.md.

    v1 and v2 stay supported because release/cic-primitives-v0.1.5.yaml (v1) and
    release/cic-primitives-v0.2.0.yaml (v2) were signed under them and must keep
    verifying. New releases are written as v3.
    """
    if envelope_version == 1:
        return {
            'createdBy': bundle.get('createdBy'),
            'releasedBy': bundle.get('release', {}).get('createdBy'),
            'specs': bundle.get('specs'),
            'validity': bundle.get('validity'),
        }
    if envelope_version in (2, 3):
        payload = json.loads(json.dumps(bundle, sort_keys=True, default=str))
        payload.pop('cic_countersign', None)
        release_block = payload.get('release')
        if isinstance(release_block, dict):
            release_block.pop('sign', None)
            release_block.pop('build_hash', None)
        return payload
    return None


SOURCE_COMMIT_RE = re.compile(r'^[0-9a-f]{40}$')
REGULAR_FILE_MODES = ('100644', '100755')


def _source_commit():
    """The commit the release is made from: `git rev-parse HEAD`, 40 lowercase hex digits.

    Envelope 3 does not allow a release without one (the contract, section 5): the
    envelope 2 habit of recording `null` when git said nothing is gone. The commit
    identifies the source state; it is not evidence of the artifacts' bytes, the
    digests are.
    """
    try:
        commit = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True,
                                check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = ''
    if not SOURCE_COMMIT_RE.match(commit):
        print("\033[91m✗ ERROR: cannot name the source commit (git rev-parse HEAD gave no "
              "40 lowercase hexadecimal digits). An envelope 3 release does not exist without one.\033[0m")
        sys.exit(1)
    return commit


# The files whose bytes the three legacy provenance digests are taken from (the working directory; see _check_release_inputs_match_commit).
PROVENANCE_FILES = (('dependency_lock', 'dependency.yaml'),
                    ('grammar', 'proposals/atom-grammar/check_grammar.py'),
                    ('grammar_schema', 'proposals/atom-grammar/instance-grammar.schema.yaml'))


def _collect_provenance(commit=None):
    """Facts about WHERE this build came from, so the signature can cover them."""
    provenance = {'envelope': RELEASE_ENVELOPE_VERSION,
                  'source_commit': commit or _source_commit()}
    for label, path in PROVENANCE_FILES:
        try:
            with open(path, 'rb') as fh:
                provenance[f'{label}_sha256'] = get_sha256_b64(fh.read())
        except OSError:
            provenance[f'{label}_sha256'] = None
    return provenance


# --- Release artifacts (docs/en/RELEASE-RECORD-CONTRACT.md, sections 6 to 8) ---
#
# The producer declares the files a release publishes, as explicit paths in
# project.yaml (compiler_settings.release_artifacts.paths). They are resolved
# against the git tree of the source commit and nothing else: not the working
# directory, not a checkout with its line-end filters, not a consumer's pin
# manifest. The declaration itself is read from that same commit.

def _git_tree(commit):
    """{path: (mode, type, oid)} of the whole tree of `commit`, directories included."""
    listing = subprocess.run(['git', 'ls-tree', '-r', '-t', '-z', '--full-tree', commit],
                             capture_output=True)
    if listing.returncode != 0:
        print(f"\033[91m✗ ERROR: cannot list the tree of {commit}: "
              f"{listing.stderr.decode('utf-8', 'replace').strip()}\033[0m")
        sys.exit(1)
    tree = {}
    for record in listing.stdout.split(b'\0'):
        if not record:
            continue
        meta, _tab, name = record.partition(b'\t')
        mode, kind, oid = meta.decode('ascii').split(' ')
        tree[name.decode('utf-8', 'surrogateescape')] = (mode, kind, oid)
    return tree


def _git_blob(oid):
    """The bytes of a blob exactly as stored: `cat-file blob` applies no filter."""
    blob = subprocess.run(['git', 'cat-file', 'blob', oid], capture_output=True)
    if blob.returncode != 0:
        print(f"\033[91m✗ ERROR: cannot read blob {oid}\033[0m")
        sys.exit(1)
    return blob.stdout


def _release_artifact_path_problem(path):
    """None when `path` is a path of the contract (section 7); otherwise what is wrong."""
    if not isinstance(path, str) or path == '':
        return 'not a non-empty string'
    try:
        path.encode('utf-8')
    except UnicodeEncodeError:
        return 'not UTF-8'
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in path):
        return 'control character'
    if '\\' in path:
        return 'backslash'
    if path.startswith('/'):
        return 'absolute'
    if path.endswith('/'):
        return 'trailing slash'
    for segment in path.split('/'):
        if segment == '':
            return 'empty segment'
        if segment in ('.', '..'):
            return f"'{segment}' segment"
    return None


def _validate_release_artifact_declaration(project, tree):
    """(reason, detail) when the declaration in a parsed project.yaml is refused (section 6), else None."""
    settings = project.get('compiler_settings') if isinstance(project, dict) else None
    declaration = settings.get('release_artifacts') if isinstance(settings, dict) else None
    if not isinstance(declaration, dict):
        return 'declaration_missing', 'compiler_settings.release_artifacts is absent'
    unknown = sorted(str(key) for key in declaration if key != 'paths')
    if unknown:
        return 'declaration_unknown_key', 'not part of this version: ' + ', '.join(unknown)
    paths = declaration.get('paths')
    if not isinstance(paths, list):
        return 'declaration_missing', 'release_artifacts.paths is absent or not a list'
    if not paths:
        return 'declaration_empty', 'release_artifacts.paths is empty'
    for path in paths:
        problem = _release_artifact_path_problem(path)
        if problem:
            return 'declaration_path_form', f'{path!r}: {problem}'
    if len(set(paths)) != len(paths):
        repeated = next(p for p in paths if paths.count(p) > 1)
        return 'declaration_path_duplicate', repr(repeated)
    for path in paths:
        if path not in tree:
            return 'declared_path_absent', f'{path!r} is not in the tree of the source commit'
    for path in paths:
        mode, kind, _oid = tree[path]
        if kind != 'blob' or mode not in REGULAR_FILE_MODES:
            return 'declared_path_not_regular', f'{path!r} is mode {mode}, type {kind}'
    return None


def _declaration_from_commit(tree):
    """The parsed project.yaml as the SOURCE COMMIT holds it ({} when it holds none, or none that reads)."""
    entry = tree.get('project.yaml')
    if entry is None or entry[1] != 'blob' or entry[0] not in REGULAR_FILE_MODES:
        return {}
    try:
        project = yaml.safe_load(_git_blob(entry[2]))
    except yaml.YAMLError:
        return {}
    return project if isinstance(project, dict) else {}


def _build_release_artifacts(paths, tree):
    """The `artifacts` block: `sha256:` + hex of each blob's bytes, sorted by the UTF-8 bytes of the path, and the digest of the sha256sum-format manifest."""
    files = []
    for path in sorted(paths, key=lambda p: p.encode('utf-8')):
        digest = 'sha256:' + get_sha256_hex(_git_blob(tree[path][2]))
        files.append({'path': path, 'digest': digest})
    manifest = ''.join(f"{entry['digest'][len('sha256:'):]}  {entry['path']}\n" for entry in files)
    return {'manifest_digest': 'sha256:' + get_sha256_hex(manifest.encode('utf-8')), 'files': files}


def _resolve_release_artifacts(commit, tree=None):
    """Declaration -> refusal or the `artifacts` block, from the git tree of `commit` only."""
    tree = _git_tree(commit) if tree is None else tree
    project = _declaration_from_commit(tree)
    refusal = _validate_release_artifact_declaration(project, tree)
    if refusal:
        print(f"\033[91m✗ ERROR: release_artifacts: {refusal[0]}: {refusal[1]}\033[0m")
        sys.exit(1)
    return _build_release_artifacts(project['compiler_settings']['release_artifacts']['paths'], tree)


def _release_schema_files():
    """The schema files a release carries as `specs`, as found in the WORKING DIRECTORY: atomic + aggregate, no examples, no index."""
    source_dir = CONFIG.get('source_dir', 'schemas')
    all_files = glob.glob(os.path.join(source_dir, '**', '*.yaml'), recursive=True)
    return sorted([
        f for f in all_files
        if os.path.basename(f) != 'index.yaml'
        and not f.endswith('.gitkeep')
        and '/examples/' not in f.replace(os.sep, '/')
        and os.path.getsize(f) > 0
    ])


def _release_schema_files_in_tree(tree):
    """The same selection as _release_schema_files, made on the git tree of the source commit (glob skips names that start with a dot)."""
    source_dir = CONFIG.get('source_dir', 'schemas').strip('/')
    selected = []
    for path, (mode, kind, oid) in tree.items():
        if kind != 'blob' or mode not in REGULAR_FILE_MODES:
            continue
        if not path.startswith(source_dir + '/') or not path.endswith('.yaml'):
            continue
        if any(part.startswith('.') for part in path.split('/')):
            continue
        if os.path.basename(path) == 'index.yaml' or '/examples/' in path:
            continue
        if len(_git_blob(oid)) > 0:
            selected.append(path)
    return sorted(selected)


# Inputs the release path cannot do without. Absent from the working directory AND from the source commit is not consistency, it is a missing input: the check says
# so itself instead of leaving it to whichever later step happens to notice (commitment.yaml: _load_valid_commitment; the grammar files: run_grammar_gate;
# project.yaml: the import of this module). dependency.yaml is optional: without it the legacy digest is recorded as null, as it always was.
REQUIRED_RELEASE_INPUTS = ('project.yaml', 'commitment.yaml',
                           'proposals/atom-grammar/check_grammar.py',
                           'proposals/atom-grammar/instance-grammar.schema.yaml')


def _check_release_inputs_match_commit(tree, schema_files):
    """Everything the record takes from the WORKING DIRECTORY must be byte-identical to the source commit's blob.

    The `artifacts` block is read from the git tree. The rest of the record is not: `specs` (their content and `meta_hash`) come from the schema files, the three
    legacy provenance digests from dependency.yaml and the two grammar files, the issuer and the developer's validity from project.yaml and commitment.yaml. A clean
    `git status` (validate_release_prerequisites) does not make those the commit's bytes: an ignored file, a file marked assume-unchanged or skip-worktree, a line-end
    filter, a symbolic link or a sparse checkout all leave the status clean. A record whose `specs` and whose `artifacts` come from two different states of the
    source would contradict itself without anyone having lied, so the compiler stops (reason `worktree_differs_from_source_commit`) before it asks Vault for anything.
    """
    read = list(schema_files) + ['project.yaml', 'commitment.yaml'] + [path for _label, path in PROVENANCE_FILES]
    problems = []
    for path in read:
        entry = tree.get(path.replace(os.sep, '/'))
        present = os.path.lexists(path)
        if not present and entry is None:
            if path in REQUIRED_RELEASE_INPUTS:
                problems.append((path, 'a required input of the release, absent from the working directory and from the source commit'))
            continue            # an optional input absent on both sides: nothing was read
        if not present:
            problems.append((path, 'missing from the working directory'))
        elif entry is None:
            problems.append((path, 'not in the source commit'))
        elif entry[1] != 'blob' or entry[0] not in REGULAR_FILE_MODES:
            problems.append((path, f'not a regular file in the source commit (mode {entry[0]}, type {entry[1]})'))
        else:
            with open(path, 'rb') as fh:
                if fh.read() != _git_blob(entry[2]):
                    problems.append((path, 'its bytes differ from the source commit'))
    for path in sorted(set(_release_schema_files_in_tree(tree)) - {p.replace(os.sep, '/') for p in schema_files}):
        problems.append((path, 'a schema file of the source commit that the working directory does not offer'))
    if problems:
        print("\033[91m✗ ERROR: worktree_differs_from_source_commit: the record would be made of two different states of the source\033[0m")
        for path, why in problems:
            print(f"    {path}: {why}")
        sys.exit(1)


def _check_specs_in_artifacts(source_paths, artifacts):
    """Every schema the record publishes as a `spec` must also be among the digested artifacts: a published schema must not be missing from the artifact manifest."""
    listed = {entry['path'] for entry in artifacts['files']}
    missing = sorted(path.replace(os.sep, '/') for path in source_paths if path.replace(os.sep, '/') not in listed)
    if missing:
        print("\033[91m✗ ERROR: spec_not_in_artifacts: the record would publish schemas that "
              "release_artifacts.paths does not list:\033[0m")
        for path in missing:
            print(f"    {path}")
        sys.exit(1)


def _check_unique_source_paths(specs):
    """Two `specs` entries must not share a `source_path` (section 7): a later one never overwrites an earlier one."""
    seen = set()
    for entry in specs:
        path = entry.get('source_path')
        if path in seen:
            print(f"\033[91m✗ ERROR: spec_source_path_duplicate: {path!r}\033[0m")
            sys.exit(1)
        seen.add(path)


def get_reproducible_repo_hash(tree_id):
    """
    Calculates a reproducible SHA256 hash of a given git tree object.
    It creates a normalized tar archive in memory and hashes its content,
    ensuring the hash is independent of file metadata like permissions or
    timestamps. The result is base64 encoded.
    """
    # Create a tar archive from the tree object
    archive_proc = subprocess.Popen(
        ['git', 'archive', '--format=tar', tree_id],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    digest_proc = subprocess.Popen(
        ['openssl', 'dgst', '-sha256', '-binary'],
        stdin=archive_proc.stdout,
        stdout=subprocess.PIPE
    )
    b64_proc = subprocess.Popen(
        ['openssl', 'base64', '-A'],
        stdin=digest_proc.stdout,
        stdout=subprocess.PIPE,
        text=True
    )
    archive_proc.stdout.close()

    repo_hash_b64 = b64_proc.communicate()[0].strip()
    archive_proc.wait()
    digest_proc.wait()

    if archive_proc.returncode != 0:
        print("\033[91m✗ ERROR: git archive failed.\033[0m")
        sys.exit(1)
    if digest_proc.returncode != 0:
        print("\033[91m✗ ERROR: openssl dgst failed.\033[0m")
        sys.exit(1)
    if b64_proc.returncode != 0:
        print("\033[91m✗ ERROR: Failed to calculate reproducible repository hash.\033[0m")
        sys.exit(1)

    return repo_hash_b64


def run_git_command(command):
    """Runs a Git command and returns its output."""
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            encoding='utf-8'
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"\033[91m✗ ERROR: Git command failed: {' '.join(command)}\033[0m")
        print(e.stderr)
        sys.exit(1)


def validate_release_prerequisites():
    """
    Ensures that all conditions for a release are met:
    1. Clean git state.
    2. Correct release branch name format.
    3. New version is the next logical increment (no gaps).
    """
    print("--- Validating Release Prerequisites ---")
    project_config = load_project_config(full_config=True)['project']

    raw_component_name = project_config.get('main_branch', 'main')
    component_name = re.sub(r'main$', '', raw_component_name)

    # 1. Check for clean git state
    git_status = run_git_command(['git', 'status', '--porcelain'])
    if git_status:
        print("\033[91m✗ ERROR: Uncommitted changes detected. Please commit or stash them before releasing.\033[0m")
        sys.exit(1)
    print("  \033[92m✓ Git working directory is clean.\033[0m")

    # 2. Validate branch name and extract version
    current_branch = run_git_command(['git', 'rev-parse', '--abbrev-ref', 'HEAD'])
    release_branch_pattern = re.compile(rf"^{re.escape(component_name)}releases/v(\d+\.\d+\.\d+)$")
    match = release_branch_pattern.match(current_branch)

    if not match:
        print(f"\033[91m✗ ERROR: You are not on a valid release branch for the '{component_name}' component.\033[0m")
        print(f"  Expected format: '{component_name}releases/vX.Y.Z'")
        print(f"  Current branch: '{current_branch}'")
        sys.exit(1)

    new_version_str = match.group(1)
    new_version = semver.Version.parse(new_version_str)
    print(f"  \033[92m✓ Valid release branch found: {current_branch} (Version: {new_version_str})\033[0m")

    # 3. Check for strict +1 version increment (no gaps)
    tag_pattern = f"{component_name}@v*.*.*"
    git_tags_raw = run_git_command(['git', 'tag', '--list', tag_pattern])
    existing_tags = git_tags_raw.split('\n') if git_tags_raw else []

    if not existing_tags:
        if new_version.major != 0 or new_version.minor != 0 or new_version.patch != 0:
            # Allowing 0.0.0 or 0.1.0 or 1.0.0 as first release
            pass
        print("  \033[92m✓ No previous tags found. Proceeding with first release.\033[0m")
    else:
        existing_versions = sorted([semver.Version.parse(tag.split('@v')[-1]) for tag in existing_tags])
        latest_version = existing_versions[-1]

        is_valid_next = False
        # Valid next patch? (e.g., 1.2.5 -> 1.2.6)
        if new_version == latest_version.bump_patch():
            is_valid_next = True
        # Valid next minor? (e.g., 1.2.5 -> 1.3.0)
        elif new_version == latest_version.bump_minor() and new_version.patch == 0:
            is_valid_next = True
        # Valid next major? (e.g., 1.2.5 -> 2.0.0)
        elif new_version == latest_version.bump_major() and new_version.minor == 0 and new_version.patch == 0:
            is_valid_next = True

        if not is_valid_next:
            print(f"\033[91m✗ ERROR: Version '{new_version_str}' is not a valid next increment.\033[0m")
            print(f"  The latest version is '{latest_version}'. Allowed next versions are:")
            print(f"  - Patch: '{latest_version.bump_patch()}'")
            print(f"  - Minor: '{latest_version.bump_minor()}'")
            print(f"  - Major: '{latest_version.bump_major()}'")
            sys.exit(1)

    print(f"  \033[92m✓ New version '{new_version_str}' is a valid increment.\033[0m")

    return new_version_str, component_name


def run_validation():
    """Runs offline validation on all schemas."""
    print("--- Running Schema Validation ---")
    try:
        meta_schema = load_yaml(CONFIG['meta_schema_file'])
        print(f"Meta-schema loaded from {CONFIG['meta_schema_file']}")
    except Exception as e:
        print(f"[FATAL] Could not load meta-schema: {e}")
        sys.exit(1)

    schema_files = glob.glob(
        os.path.join(CONFIG['meta_schemas_dir'], '**', '*.meta.yaml'),
        recursive=True
    )
    # Exclude the meta-schema itself from validation
    schema_files = [f for f in schema_files if f != CONFIG.get('meta_schema_file')]

    all_valid = True
    for schema_file in schema_files:
        print(f"  Validating {schema_file}...")
        try:
            schema_instance = load_yaml(schema_file)
            validate(instance=schema_instance, schema=meta_schema)
            print("  \033[92m✓ OK\033[0m")
        except Exception as e:
            print(f"  \033[91m✗ ERROR: {e}\033[0m")
            all_valid = False

    if not all_valid:
        print("\nValidation failed for one or more schemas.")
        sys.exit(1)
    else:
        print("\nAll schemas are valid.")


def _require_vault_connection(vault_addr):
    """Returns the CA bundle path every Vault request is verified against.

    Exits before any request is made, so no credential leaves the process, unless
    VAULT_ADDR is https and VAULT_CACERT names a readable file holding at least
    one certificate. There is no fallback: verification is never disabled and no
    other trust store is substituted.
    """
    if not vault_addr.lower().startswith('https://'):
        print("[FATAL] VAULT_ADDR must be an https:// address.")
        sys.exit(1)
    cacert = os.getenv('VAULT_CACERT')
    if not cacert:
        print("[FATAL] VAULT_CACERT must name the CA certificate of the Vault server.")
        sys.exit(1)
    if not os.path.isfile(cacert):
        print(f"[FATAL] VAULT_CACERT is not a file: {cacert}")
        sys.exit(1)
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cafile=cacert)
    except (OSError, ValueError) as e:
        print(f"[FATAL] VAULT_CACERT is not a usable CA certificate file ({cacert}): {e}")
        sys.exit(1)
    return cacert


def _vault_sign(content_hash_b64, vault_addr, vault_token, key_name, verify_tls):
    """Signs a pre-hashed digest via Vault Transit. Returns the signature string."""
    headers = {'X-Vault-Token': vault_token}
    payload = {'input': content_hash_b64, 'prehashed': True}
    resp = requests.post(
        f"{vault_addr}/v1/transit/sign/{key_name}",
        json=payload, headers=headers, verify=verify_tls
    )
    if resp.status_code != 200:
        print(f"\033[91m✗ ERROR: Vault sign failed ({resp.status_code}): {resp.text}\033[0m")
        sys.exit(1)
    return resp.json()['data']['signature']


def _vault_get_cert(vault_addr, vault_token, cert_path, verify_tls):
    """Reads a PEM cert from Vault KV v2. cert_path format: 'mount/secret-name/key'."""
    parts = cert_path.split('/', 2)
    if len(parts) != 3:
        print("\033[91m✗ ERROR: VAULT_CERT_PATH must be 'mount/secret-name/key'.\033[0m")
        sys.exit(1)
    mount, secret, key = parts
    headers = {'X-Vault-Token': vault_token}
    resp = requests.get(
        f"{vault_addr}/v1/{mount}/data/{secret}",
        headers=headers, verify=verify_tls
    )
    if resp.status_code != 200:
        print(f"\033[91m✗ ERROR: Vault cert fetch failed ({resp.status_code}): {resp.text}\033[0m")
        sys.exit(1)
    return resp.json()['data']['data'][key]


def _verify_cert_signature(cert_pem, vault_signature, content_hash_b64):
    """Verifies a Vault Transit ECDSA signature against a PEM certificate's public key.

    vault_signature format: "vault:v1:<base64-DER>"
    content_hash_b64: base64-encoded SHA256 digest (the pre-hashed input to Vault Transit)

    Returns (ok: bool, reason: str)
    """
    try:
        from cryptography.x509 import load_pem_x509_certificate
        from cryptography.hazmat.primitives.asymmetric.ec import ECDSA
        from cryptography.hazmat.primitives.asymmetric import utils as asym_utils
        from cryptography.hazmat.primitives import hashes
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        return False, "cryptography library not available (pip install cryptography)"

    try:
        cert = load_pem_x509_certificate(cert_pem.encode('utf-8'))
        public_key = cert.public_key()
    except Exception as e:
        return False, f"Certificate parse error: {e}"

    # Certificate temporal validity
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        not_before = cert.not_valid_before_utc
        not_after = cert.not_valid_after_utc
    except AttributeError:
        # cryptography < 42 compat
        not_before = cert.not_valid_before.replace(tzinfo=datetime.timezone.utc)
        not_after = cert.not_valid_after.replace(tzinfo=datetime.timezone.utc)

    if now < not_before or now > not_after:
        return False, f"Certificate not valid: {not_before.date()} → {not_after.date()}"

    # Extract DER signature bytes from Vault Transit format
    prefix = "vault:v1:"
    if not vault_signature.startswith(prefix):
        return False, f"Unexpected signature format (expected 'vault:v1:...'): {vault_signature[:24]}"
    try:
        sig_bytes = base64.b64decode(vault_signature[len(prefix):])
        hash_bytes = base64.b64decode(content_hash_b64)
    except Exception as e:
        return False, f"Base64 decode error: {e}"

    try:
        public_key.verify(sig_bytes, hash_bytes, ECDSA(asym_utils.Prehashed(hashes.SHA256())))
        return True, "OK"
    except InvalidSignature:
        return False, "Signature does not match certificate public key"
    except Exception as e:
        return False, f"Verification error: {e}"


def _verify_cert_chain(cert_pem, issuer_pem):
    """Verifies that `cert_pem` was issued by `issuer_pem`, and that both are in date.

    Returns (ok: bool, reason: str). This proves ISSUANCE, not trust: the issuer
    is whatever PEM it was handed. Pinning the issuer against an out-of-band
    trust anchor is the caller's job — see run_verify_release's --trust-root.
    """
    try:
        from cryptography.x509 import load_pem_x509_certificate
        from cryptography.hazmat.primitives.asymmetric.ec import ECDSA, EllipticCurvePublicKey
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        return False, "cryptography library not available"

    try:
        cert = load_pem_x509_certificate(cert_pem.encode('utf-8'))
        issuer = load_pem_x509_certificate(issuer_pem.encode('utf-8'))
    except Exception as e:
        return False, f"Certificate parse error: {e}"

    now = datetime.datetime.now(datetime.timezone.utc)
    for label, c in (("certificate", cert), ("root certificate", issuer)):
        not_before = getattr(c, 'not_valid_before_utc', None) or c.not_valid_before.replace(
            tzinfo=datetime.timezone.utc)
        not_after = getattr(c, 'not_valid_after_utc', None) or c.not_valid_after.replace(
            tzinfo=datetime.timezone.utc)
        if now < not_before:
            return False, f"{label} is not valid yet ({not_before.date()})"
        if now > not_after:
            return False, f"{label} expired on {not_after.date()}"

    if cert.issuer != issuer.subject:
        return False, (f"issuer mismatch: certificate says '{cert.issuer.rfc4514_string()}', "
                       f"root subject is '{issuer.subject.rfc4514_string()}'")

    try:
        pub = issuer.public_key()
        if isinstance(pub, EllipticCurvePublicKey):
            pub.verify(cert.signature, cert.tbs_certificate_bytes,
                       ECDSA(cert.signature_hash_algorithm))
        else:
            from cryptography.hazmat.primitives.asymmetric import padding
            pub.verify(cert.signature, cert.tbs_certificate_bytes,
                       padding.PKCS1v15(), cert.signature_hash_algorithm)
        return True, "OK"
    except InvalidSignature:
        return False, "certificate was not issued by this root"
    except Exception as e:
        return False, f"chain verification error: {e}"


def _cert_fingerprint(cert_pem):
    """SHA256 fingerprint of a PEM certificate, for pinning comparisons."""
    try:
        from cryptography.x509 import load_pem_x509_certificate
        from cryptography.hazmat.primitives import hashes as _h
        cert = load_pem_x509_certificate(cert_pem.encode('utf-8'))
        return base64.b64encode(cert.fingerprint(_h.SHA256())).decode()
    except Exception:
        return None


def _load_valid_commitment(require_signature=True):
    """Loads commitment.yaml, and proves it says what it was signed to say.

    Until 2026-08-13 this checked two things: that `kind` was
    `DeveloperCommitment`, and that today fell inside the validity window. It
    did NOT recompute the pledge hash and did NOT verify the pledge signature,
    so a hand-written commitment with invented `createdBy` fields and any
    certificate was accepted as long as the dates were plausible. The release
    signature would then close cleanly over that claim: a consistent artifact
    asserting a developer identity nothing had checked.

    What this proves now:

      * the pledge hash is a recomputation over {createdBy, validity} — the
        exact payload run_pledge() signs, so the fields cannot be edited after
        signing;
      * the signature verifies against the certificate carried in `createdBy`.

    What it still does NOT prove, and the caller must not assume: that the
    certificate belongs to anyone in particular. Someone signing their own
    forged commitment with their own key passes both checks — the artifact is
    self-consistent, which is not the same as authentic. Anchoring the developer
    certificate to a trust root is the separate step, and `verify-release
    --trust-root` is where it belongs.
    """
    if not os.path.isfile('commitment.yaml'):
        print("\033[91m✗ ERROR: commitment.yaml not found. Run 'make pledge' first.\033[0m")
        sys.exit(1)
    commitment = load_yaml('commitment.yaml')
    if commitment.get('kind') != 'DeveloperCommitment':
        print(f"\033[91m✗ ERROR: commitment.yaml has unexpected kind: {commitment.get('kind')}\033[0m")
        sys.exit(1)

    validity = commitment.get('validity', {})
    today = datetime.datetime.now(datetime.timezone.utc).date()
    valid_from = datetime.date.fromisoformat(validity.get('from', '1970-01-01'))
    valid_until = datetime.date.fromisoformat(validity.get('until', '1970-01-01'))
    if not (valid_from <= today <= valid_until):
        print("\033[91m✗ ERROR: Developer commitment is not valid today. Run 'make pledge' to renew.\033[0m")
        print(f"  valid_from: {valid_from}, valid_until: {valid_until}, today: {today}")
        sys.exit(1)

    if require_signature:
        created_by = commitment.get('createdBy') or {}
        pledge = commitment.get('pledge') or {}
        recorded_hash = pledge.get('content_hash', '')
        pledge_sign = pledge.get('sign', '')
        cert_pem = created_by.get('certificate', '')

        if not recorded_hash or not pledge_sign:
            print("\033[91m✗ ERROR: commitment.yaml carries no signed pledge "
                  "(content_hash and sign are required).\033[0m")
            sys.exit(1)
        if not cert_pem:
            print("\033[91m✗ ERROR: commitment.yaml has no createdBy.certificate — "
                  "the pledge signature cannot be checked against anything.\033[0m")
            sys.exit(1)

        # The payload run_pledge() signs, recomputed from what the file says now.
        recomputed = get_sha256_b64(to_canonical_json(
            {'createdBy': created_by, 'validity': validity}))
        if recomputed != recorded_hash:
            print("\033[91m✗ ERROR: commitment.yaml pledge hash MISMATCH — the "
                  "createdBy or validity block was changed after signing.\033[0m")
            print(f"  recorded:   {recorded_hash[:24]}...")
            print(f"  recomputed: {recomputed[:24]}...")
            sys.exit(1)

        ok, reason = _verify_cert_signature(cert_pem, pledge_sign, recorded_hash)
        if not ok:
            print(f"\033[91m✗ ERROR: pledge signature FAILED: {reason}\033[0m")
            sys.exit(1)
        print(f"  \033[92m✓ Pledge signature verified over {{createdBy, validity}}\033[0m")

    print(f"  \033[92m✓ Developer commitment valid: {valid_from} → {valid_until}\033[0m")
    return commitment


def run_pledge():
    """Generates a signed developer commitment (validity + createdBy) to commitment.yaml.

    This is a pre-release step. The developer asserts responsibility for the project
    for the declared validity period, binding their X.509 certificate to the hash
    before Vault signs it.
    """
    print("--- Developer Pledge ---")

    vault_addr = os.getenv('VAULT_ADDR')
    vault_token = os.getenv('VAULT_TOKEN')

    if not vault_addr or not vault_token:
        print("[FATAL] VAULT_ADDR and VAULT_TOKEN must be set.")
        sys.exit(1)

    verify_tls = _require_vault_connection(vault_addr)

    full_config = load_project_config(full_config=True)
    project = full_config.get('project', {})
    settings = full_config.get('compiler_settings', {})

    vault_key = settings.get('vault_key_name', 'cic-my-sign-key')
    vault_cert_path = settings.get('vault_cert_path') or os.getenv('VAULT_CERT_PATH')
    owner_name = project.get('owner', '')
    owner_email = settings.get('owner_email') or next(
        (c['value'] for c in project.get('contacts', []) if c.get('type') == 'email'), ''
    )
    validity_days = int(settings.get('validity_days', 365))

    if not vault_cert_path:
        print("[FATAL] vault_cert_path must be set in project.yaml (compiler_settings) or VAULT_CERT_PATH env.")
        sys.exit(1)

    # 1. Fetch developer certificate from Vault KV
    print(f"  Fetching certificate from Vault ({vault_cert_path})...")
    cert_pem = _vault_get_cert(vault_addr, vault_token, vault_cert_path, verify_tls)
    print("  \033[92m✓ Certificate obtained.\033[0m")

    # 2. Build validity and createdBy blocks
    now = datetime.datetime.now(datetime.timezone.utc)
    valid_from = now.strftime('%Y-%m-%d')
    valid_until = (now + datetime.timedelta(days=validity_days)).strftime('%Y-%m-%d')

    validity = {'from': valid_from, 'until': valid_until}
    created_by = {
        'name': owner_name,
        'email': owner_email,
        'certificate': cert_pem,
    }

    # 3. Hash the pledge payload — certificate is inside the payload before signing
    pledge_payload = {'createdBy': created_by, 'validity': validity}
    content_hash = get_sha256_b64(to_canonical_json(pledge_payload))
    print(f"  Pledge hash: {content_hash[:24]}...")

    # 4. Sign via Vault Transit
    print(f"  Signing with Vault key '{vault_key}'...")
    signature = _vault_sign(content_hash, vault_addr, vault_token, vault_key, verify_tls)
    print("  \033[92m✓ Pledge signed.\033[0m")

    # 5. Write commitment.yaml
    commitment = {
        'kind': 'DeveloperCommitment',
        'created': now.isoformat(),
        'validity': validity,
        'createdBy': created_by,
        'pledge': {
            'content_hash': content_hash,
            'sign': signature,
        },
    }
    write_yaml('commitment.yaml', commitment)
    print(f"\n  \033[92m✓ commitment.yaml created.\033[0m")
    print(f"  Developer : {owner_name} <{owner_email}>")
    print(f"  Valid from: {valid_from}")
    print(f"  Valid until: {valid_until}")
    print(f"\n  \033[93mNext step: commit commitment.yaml, then run 'make release'.\033[0m")


# The node-name grammar version this tool (the processing context of a release) expects the pinned grammar to declare
# (proposals/atom-grammar, schemas/atomic/shape.yaml spec.node_name_grammar.version). It is bound to the pin's; a difference refuses the release.
NODE_NAME_GRAMMAR_CONTEXT = 2


def run_grammar_gate():
    """Refuses to release a composition the atom grammar rejects.

    This lives in the tool, not in the Makefile. `make release` could be given
    the grammar step and it would still be bypassable by calling
    `python tools/compiler.py release` directly — and a gate that a direct call
    walks around is a convention, not a gate.

    Imported by path rather than installed: the grammar is a sibling artifact in
    this repository, not a package, and vendoring a copy here is the drift this
    repository spends its effort preventing.
    """
    import importlib.util

    grammar_path = os.path.join('proposals', 'atom-grammar', 'check_grammar.py')
    if not os.path.isfile(grammar_path):
        print(f"\033[91m✗ ERROR: {grammar_path} not found — cannot check the "
              f"compositions this release would ship.\033[0m")
        sys.exit(1)

    spec = importlib.util.spec_from_file_location("_cic_atom_grammar", grammar_path)
    grammar = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(grammar)
        validator = grammar.load_schema(node_name_grammar=NODE_NAME_GRAMMAR_CONTEXT)
    except Exception as e:
        code = getattr(e, "code", None)
        print(f"\033[91m✗ ERROR: cannot load the atom grammar: {(code + ': ') if code else ''}{e}\033[0m")
        sys.exit(1)

    # The grammar's own self-test runs FIRST. CI runs it separately, so this
    # path was protected in practice — but a release must not depend on
    # something else having checked the checker. A grammar whose negative
    # fixtures no longer fail proves nothing about the compositions it then
    # approves.
    print("--- Atom grammar: self-test ---")
    grammar_self_test = getattr(grammar, 'self_test', None)
    if grammar_self_test is None:
        print("\033[91m✗ ERROR: the grammar has no self-test — nothing establishes "
              "that it is capable of rejecting anything.\033[0m")
        sys.exit(1)
    if grammar_self_test(validator) != 0:
        print("\033[91m✗ ERROR: the grammar's own self-test failed. Its findings "
              "about the compositions below cannot be trusted.\033[0m")
        sys.exit(1)

    compositions = sorted(
        glob.glob(os.path.join('schemas', 'examples', '*.yaml'))
        + glob.glob(os.path.join('schemas', 'domain', '*.yaml')))

    print("--- Atom grammar (compositions this release would ship) ---")
    total_findings = 0
    for path in compositions:
        try:
            with open(path, 'r') as fh:
                docs = [d for d in yaml.safe_load_all(fh) if d is not None]
        except yaml.YAMLError as e:
            print(f"  \033[91m✗ {path}: unparseable: {e}\033[0m")
            total_findings += 1
            continue
        findings = []
        for doc in docs:
            findings.extend(grammar.check_document(doc, validator))
        if findings:
            total_findings += len(findings)
            print(f"  \033[91m✗ {path} ({len(findings)} finding)\033[0m")
            for f in findings:
                print(f"      [{f.rule}] {f.path}: {f.message}")
        else:
            print(f"  \033[92m✓ {path}\033[0m")

    if total_findings:
        print(f"\n\033[91m✗ ERROR: {total_findings} grammar finding(s). A release "
              f"must not ship a composition the grammar rejects.\033[0m")
        sys.exit(1)
    print(f"  \033[92m✓ {len(compositions)} composition(s) satisfy the grammar.\033[0m")


def run_release():
    """Builds a signed PrimitiveRelease bundle artifact into release/."""
    print("--- Running Schema Release ---")
    release_version, component_name = validate_release_prerequisites()
    run_grammar_gate()

    # The artifacts are fixed before anything is asked of Vault: a declaration that is
    # refused must not cost a signature, and the commit that names them is the one the
    # record will carry.
    source_commit = _source_commit()
    tree = _git_tree(source_commit)
    artifacts = _resolve_release_artifacts(source_commit, tree)
    print(f"  \033[92m✓ {len(artifacts['files'])} release artifacts digested from the tree of "
          f"{source_commit[:12]}\033[0m")
    # ... and nothing else of the record may come from a different state than that tree
    schema_files = _release_schema_files()
    _check_release_inputs_match_commit(tree, schema_files)
    _check_specs_in_artifacts(schema_files, artifacts)
    print("  \033[92m✓ the schema files, project.yaml, commitment.yaml and the provenance inputs "
          "are the source commit's bytes\033[0m")

    vault_addr = os.getenv('VAULT_ADDR')
    vault_token = os.getenv('VAULT_TOKEN')

    if not vault_addr or not vault_token:
        print("[FATAL] VAULT_ADDR and VAULT_TOKEN must be set for release.")
        sys.exit(1)

    verify_tls = _require_vault_connection(vault_addr)

    # 1. Load and verify developer commitment (must exist and be within validity window)
    print("--- Verifying Developer Commitment ---")
    commitment = _load_valid_commitment()
    validity = commitment['validity']
    created_by = commitment['createdBy']

    # 2. Fetch release issuer certificate from Vault
    full_config = load_project_config(full_config=True)
    settings = full_config.get('compiler_settings', {})
    project = full_config.get('project', {})
    vault_key = settings.get('vault_key_name', 'cic-my-sign-key')
    vault_cert_path = settings.get('vault_cert_path') or os.getenv('VAULT_CERT_PATH')
    if not vault_cert_path:
        print("[FATAL] vault_cert_path must be set in project.yaml or VAULT_CERT_PATH env.")
        sys.exit(1)
    print(f"--- Fetching release issuer certificate ({vault_cert_path}) ---")
    release_cert_pem = _vault_get_cert(vault_addr, vault_token, vault_cert_path, verify_tls)
    print("  \033[92m✓ Release certificate obtained.\033[0m")
    release_owner_name = project.get('owner', '')
    release_owner_email = settings.get('owner_email') or next(
        (c['value'] for c in project.get('contacts', []) if c.get('type') == 'email'), ''
    )
    release_created_by = {
        'name': release_owner_name,
        'email': release_owner_email,
        'certificate': release_cert_pem,
    }

    # 3. Validate everything before building the artifact
    run_validation()
    run_primitive_validation()
    run_domain_compatibility_check()

    # 4. The schema files were collected (and checked against the source commit) above
    print(f"--- Building release bundle ({len(schema_files)} schemas) ---")

    # 5. Build specs[] — meta_hash over raw file bytes, version placeholder injected in spec content
    specs = []
    release_version_str = f"v{release_version}"
    for schema_file in schema_files:
        with open(schema_file, 'rb') as fh:
            raw = fh.read()
        meta_hash = get_sha256_b64(raw)
        spec_data = _inject_version(yaml.safe_load(raw), release_version_str)
        specs.append({
            'id': os.path.splitext(os.path.basename(schema_file))[0],
            'source_path': schema_file.replace(os.sep, '/'),
            'meta_hash': meta_hash,
            'spec': spec_data,
        })
        print(f"  - {schema_file}: {meta_hash[:16]}...")

    _check_unique_source_paths(specs)
    _check_specs_in_artifacts([entry['source_path'] for entry in specs], artifacts)

    # 6. Build hash: {createdBy (developer), release.createdBy (issuer), specs, validity}
    #    Both certificates are cryptographically bound before Vault signs.
    #    Future: this will become a Merkle tree root over CI artifact layers.
    # 6b. Assemble the bundle FIRST, then hash it: under envelope v2 the
    #     signature covers the whole artifact, so the artifact has to exist
    #     before the hash can be taken.
    project_name = full_config.get('project', {}).get('name', 'XXprimitivesXX')
    bundle = {
        'kind': 'PrimitiveRelease',
        'version': release_version,
        'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'validity': validity,
        'createdBy': created_by,
        'specs': specs,
        'provenance': _collect_provenance(source_commit),
        'artifacts': artifacts,
        'release': {
            'envelope': RELEASE_ENVELOPE_VERSION,
            'createdBy': release_created_by,
        },
    }
    hash_payload = _release_hash_payload(bundle, RELEASE_ENVELOPE_VERSION)
    build_hash = get_sha256_b64(to_canonical_json(hash_payload))
    print(f"  - Build hash (envelope v{RELEASE_ENVELOPE_VERSION}): {build_hash[:16]}...")

    # 7. Sign via Vault Transit (one call for the entire bundle)
    print(f"  - Signing with Vault key '{vault_key}'...")
    signature = _vault_sign(build_hash, vault_addr, vault_token, vault_key, verify_tls)
    print("  \033[92m✓ Vault signature obtained.\033[0m")

    # 8. Write the bundle artifact
    bundle['release']['build_hash'] = build_hash
    bundle['release']['sign'] = signature

    os.makedirs('release', exist_ok=True)
    artifact_path = os.path.join('release', f"{project_name}-v{release_version}.yaml")
    write_yaml(artifact_path, bundle)
    print(f"\n  \033[92m✓ Release artifact: {artifact_path}\033[0m")
    print(f"  \033[93mACTION REQUIRED: git add {artifact_path} && git commit -m 'release: {release_version}' && git tag {component_name}@v{release_version}\033[0m")


def run_primitive_validation():
    """Validates all primitive YAML files in schemas/ against schemas/index.yaml."""
    primitive_schema_file = CONFIG.get('primitive_schema_file')
    if not primitive_schema_file:
        return
    print("--- Validating primitive schemas ---")
    try:
        index = load_yaml(primitive_schema_file)
        primitive_meta_schema = index['spec']
        print(f"Primitive meta-schema loaded from {primitive_schema_file}")
    except Exception as e:
        print(f"[FATAL] Could not load primitive meta-schema: {e}")
        sys.exit(1)

    source_dir = CONFIG.get('source_dir', 'schemas')
    schema_files = glob.glob(
        os.path.join(source_dir, '**', '*.yaml'),
        recursive=True
    )
    schema_files = [
        f for f in schema_files
        if not os.path.basename(f) == 'index.yaml'
        and not f.endswith('.gitkeep')
        and os.path.join('examples', 'invalid') not in f.replace(os.sep, '/')
        and os.path.getsize(f) > 0
    ]

    all_valid = True
    for schema_file in sorted(schema_files):
        print(f"  Validating {schema_file}...")
        try:
            instance = load_yaml(schema_file)
            if instance is None:
                continue
            validate(instance=instance, schema=primitive_meta_schema)
            print("  \033[92m✓ OK\033[0m")
        except Exception as e:
            print(f"  \033[91m✗ ERROR in {schema_file}: {e}\033[0m")
            all_valid = False

    if not all_valid:
        print("\nPrimitive validation failed.")
        sys.exit(1)
    else:
        print(f"\nAll {len(schema_files)} primitive schemas are valid.")


def run_domain_compatibility_check():
    """Phase 6.3: Verify DomainComposition slot compatibility with base aggregate.

    sealed  → must NOT be defined in DomainComposition
    required → MUST be defined in DomainComposition
    defaulted → may be defined (no type enforcement yet — D-008)
    """
    primitive_schema_file = CONFIG.get('primitive_schema_file')
    if not primitive_schema_file:
        return

    source_dir = CONFIG.get('source_dir', 'schemas')
    all_files = glob.glob(os.path.join(source_dir, '**', '*.yaml'), recursive=True)

    domain_files = []
    for f in all_files:
        if os.path.basename(f) == 'index.yaml' or f.endswith('.gitkeep'):
            continue
        if os.path.join('examples', 'invalid') in f.replace(os.sep, '/'):
            continue
        try:
            data = load_yaml(f)
            if data and data.get('spec', {}).get('kind') == 'DomainComposition':
                domain_files.append(f)
        except Exception:
            pass

    if not domain_files:
        return

    print("--- Checking DomainComposition compatibility ---")
    all_valid = True

    for domain_file in sorted(domain_files):
        print(f"  Checking {domain_file}...")
        try:
            domain = load_yaml(domain_file)
            spec = domain.get('spec', {})
            base_ref = spec.get('base', {}).get('ref')

            if not base_ref:
                print(f"  \033[93m⚠ WARNING: no base.ref, skipping\033[0m")
                continue

            base = load_yaml(base_ref)
            base_slots = base.get('spec', {}).get('slots', {})
            domain_slot_keys = set(spec.keys()) - {'kind', 'base'}

            errors = []
            for slot_name, slot_def in base_slots.items():
                mode = slot_def.get('mode')
                if mode == 'sealed' and slot_name in domain_slot_keys:
                    errors.append(f"sealed slot '{slot_name}' must not be overridden")
                elif mode == 'required' and slot_name not in domain_slot_keys:
                    errors.append(f"required slot '{slot_name}' is missing")

            if errors:
                for err in errors:
                    print(f"  \033[91m✗ {err}\033[0m")
                all_valid = False
            else:
                print(f"  \033[92m✓ OK\033[0m")
        except Exception as e:
            print(f"  \033[91m✗ ERROR: {e}\033[0m")
            all_valid = False

    if not all_valid:
        print("\nDomain compatibility check failed.")
        sys.exit(1)
    else:
        print(f"\nAll {len(domain_files)} DomainComposition files are compatible.")


def run_verify_release(artifact_path, strict=False, trust_root=None):
    """Verifies a PrimitiveRelease bundle: schema validation, build_hash, and meta_hash checks.

    strict=True: meta_hash mismatches against local source files are a hard failure.
    strict=False (default): meta_hash mismatches are reported as warnings only.
    """
    mode_label = " [STRICT]" if strict else ""
    print(f"--- Verifying release artifact: {artifact_path}{mode_label} ---")

    try:
        bundle = load_yaml(artifact_path)
    except Exception as e:
        print(f"\033[91m✗ ERROR: Cannot load artifact: {e}\033[0m")
        sys.exit(1)

    # Validate against release.schema.yaml if it exists
    release_schema_path = 'release.schema.yaml'
    if os.path.isfile(release_schema_path):
        try:
            from jsonschema import validate as jvalidate, ValidationError as JValidationError
            release_schema = load_yaml(release_schema_path)
            jvalidate(instance=bundle, schema=release_schema)
            print(f"  \033[92m✓ Schema valid (release.schema.yaml)\033[0m")
        except JValidationError as e:
            print(f"\033[91m✗ Schema validation failed: {e.message}\033[0m")
            sys.exit(1)
    else:
        print(f"  \033[93m⚠ release.schema.yaml not found — skipping schema validation\033[0m")

    if bundle.get('kind') != 'PrimitiveRelease':
        print(f"\033[91m✗ ERROR: Expected kind=PrimitiveRelease, got: {bundle.get('kind')}\033[0m")
        sys.exit(1)
    print(f"  kind:    PrimitiveRelease")
    print(f"  version: {bundle.get('version')}")
    print(f"  timestamp: {bundle.get('timestamp')}")

    specs = bundle.get('specs', [])
    print(f"  specs[]: {len(specs)} entries")

    validity = bundle.get('validity')
    created_by = bundle.get('createdBy')
    release_block = bundle.get('release', {})
    release_created_by = release_block.get('createdBy', {})

    # Verify developer commitment fields
    if not created_by or not created_by.get('certificate'):
        print(f"  \033[91m✗ createdBy.certificate missing — bundle lacks developer commitment\033[0m")
        sys.exit(1)
    print(f"  createdBy:  {created_by.get('name')} <{created_by.get('email')}>")

    # Verify release issuer fields
    if not release_created_by or not release_created_by.get('certificate'):
        print(f"  \033[91m✗ release.createdBy.certificate missing — release issuer not bound\033[0m")
        sys.exit(1)
    print(f"  releasedBy: {release_created_by.get('name')} <{release_created_by.get('email')}>")

    if validity:
        today = datetime.datetime.now(datetime.timezone.utc).date()
        valid_from = datetime.date.fromisoformat(validity.get('from', '1970-01-01'))
        valid_until = datetime.date.fromisoformat(validity.get('until', '1970-01-01'))
        if valid_from <= today <= valid_until:
            print(f"  \033[92m✓ Maintenance commitment valid: {valid_from} → {valid_until}\033[0m")
        else:
            print(f"  \033[93m⚠ Maintenance commitment expired: {valid_from} → {valid_until} (today: {today})\033[0m")
    else:
        print(f"  \033[93m⚠ No validity block found in bundle\033[0m")

    recorded_hash = release_block.get('build_hash', '')

    envelope_version = release_block.get('envelope', 1)
    if envelope_version not in (1, 2, 3):
        print(f"  \033[91m✗ unknown release envelope version: {envelope_version}\033[0m")
        sys.exit(1)
    hash_payload = _release_hash_payload(bundle, envelope_version)
    recomputed_hash = get_sha256_b64(to_canonical_json(hash_payload))
    print(f"  release envelope: v{envelope_version}"
          f"{'  (legacy — signs four members only)' if envelope_version == 1 else ''}")

    if recomputed_hash == recorded_hash:
        print(f"\n  \033[92m✓ build_hash verified: {recomputed_hash[:24]}...\033[0m")
    else:
        print(f"\n  \033[91m✗ build_hash MISMATCH\033[0m")
        print(f"    recorded:   {recorded_hash}")
        print(f"    recomputed: {recomputed_hash}")
        sys.exit(1)

    # Optional: verify meta_hash against local source files if they exist
    mismatches = []
    for entry in specs:
        src = entry.get('source_path', '')
        recorded_meta = entry.get('meta_hash', '')
        if src and os.path.isfile(src):
            with open(src, 'rb') as fh:
                actual_meta = get_sha256_b64(fh.read())
            if actual_meta != recorded_meta:
                mismatches.append(f"{src}: recorded={recorded_meta[:12]}... actual={actual_meta[:12]}...")

    local_checked = sum(1 for e in specs if os.path.isfile(e.get('source_path', '')))

    if mismatches:
        label = "\033[91m✗\033[0m" if strict else "\033[93m⚠\033[0m"
        severity = "ERROR" if strict else "WARNING"
        print(f"\n  {label} meta_hash {severity}: source files differ from bundle ({len(mismatches)}/{local_checked}):")
        for m in mismatches:
            print(f"    {m}")
        if strict:
            print(f"  \033[91m✗ Strict mode: working tree must match the release bundle exactly.\033[0m")
            sys.exit(1)
    else:
        if local_checked:
            print(f"  \033[92m✓ meta_hash verified for {local_checked} local source files\033[0m")

    # Signature verification against release issuer certificate — mandatory
    print(f"\n--- Signature Verification ---")
    cert_pem = release_created_by.get('certificate', '')
    release_sign = release_block.get('sign', '')

    if not cert_pem:
        print(f"  \033[91m✗ release.createdBy.certificate missing — cannot verify signature\033[0m")
        sys.exit(1)
    if not release_sign:
        print(f"  \033[91m✗ release.sign missing — bundle is unsigned\033[0m")
        sys.exit(1)
    if not recorded_hash:
        print(f"  \033[91m✗ release.build_hash missing — cannot verify signature\033[0m")
        sys.exit(1)

    ok, reason = _verify_cert_signature(cert_pem, release_sign, recorded_hash)
    if ok:
        print(f"  \033[92m✓ Release signature verified (ECDSA, certificate public key)\033[0m")
    else:
        print(f"  \033[91m✗ Release signature FAILED: {reason}\033[0m")
        sys.exit(1)

    # ── Developer pledge, and whether this bundle is the one it covers ──────
    #
    # Verifying the pledge signature is only half of it. The question a
    # PrimitiveRelease implicitly answers is "who committed to this artifact",
    # and that needs the bundle's createdBy to BE the pledged one — otherwise a
    # valid pledge sits next to a bundle claiming a different developer, and
    # both check out separately.
    pledge_verified = False
    pledge_binds_bundle = False
    if os.path.isfile('commitment.yaml'):
        try:
            commitment = load_yaml('commitment.yaml')
            pledge = commitment.get('pledge', {}) or {}
            pledge_created_by = commitment.get('createdBy', {}) or {}
            pledge_validity = commitment.get('validity', {}) or {}
            recorded = pledge.get('content_hash', '')
            pledge_sign = pledge.get('sign', '')
            pledge_cert = pledge_created_by.get('certificate', '')

            if not (recorded and pledge_sign and pledge_cert):
                print("  \033[93m⚠ commitment.yaml carries no complete signed pledge — "
                      "not verified\033[0m")
            else:
                recomputed = get_sha256_b64(to_canonical_json(
                    {'createdBy': pledge_created_by, 'validity': pledge_validity}))
                if recomputed != recorded:
                    print("  \033[91m✗ Pledge hash MISMATCH — commitment.yaml was edited "
                          "after signing\033[0m")
                    sys.exit(1)
                ok, reason = _verify_cert_signature(pledge_cert, pledge_sign, recorded)
                if not ok:
                    print(f"  \033[91m✗ Pledge signature FAILED: {reason}\033[0m")
                    sys.exit(1)
                pledge_verified = True
                print("  \033[92m✓ Pledge signature verified over "
                      "{createdBy, validity}\033[0m")

                # Reported, NOT enforced. commitment.yaml is the LOCAL
                # developer's pledge, and verifying someone else's artifact is
                # the normal case — a foreign bundle naming a different
                # developer is correct, not a forgery. Exiting here would have
                # made verify-release usable only on one's own releases.
                #
                # The real fix is for the bundle to carry the pledge it is
                # covered by, so the binding travels with the artifact. Under
                # envelope v2 that block would be signed automatically. Until
                # then this states what the local file can and cannot say.
                if created_by == pledge_created_by:
                    pledge_binds_bundle = True
                    print("  \033[92m✓ This bundle names the developer your local "
                          "pledge covers\033[0m")
                else:
                    print("  \033[93m·\033[0m your local pledge covers a different "
                          "developer than this bundle names — expected when "
                          "verifying someone else's artifact")
        except SystemExit:
            raise
        except Exception as e:
            print(f"  \033[93m⚠ Could not verify pledge: {e}\033[0m")
    else:
        print("  \033[93m⚠ commitment.yaml not found — pledge not verified\033[0m")

    # ── CIC counter-signature ───────────────────────────────────────────────
    #
    # The schema has described this block since v0.1.5 and the released bundle
    # carries a fully populated one — authority certificate, root certificate
    # and signature — while the verifier never looked at any of it. A bundle
    # whose countersign was replaced with garbage still reported success.
    print(f"\n--- CIC Counter-signature ---")
    countersign = bundle.get('cic_countersign')
    countersigned = False
    chain_ok = False
    root_fingerprint = None

    if not countersign:
        print(f"  \033[93m⚠ absent — this artifact carries no CIC counter-signature\033[0m")
    else:
        authority = countersign.get('authority', {}) or {}
        auth_name = authority.get('name', '(unnamed)')
        auth_cert = authority.get('certificate', '')
        auth_root = authority.get('root_certificate', '')
        payload_name = countersign.get('signed_payload', '')
        cs_sign = countersign.get('sign', '')

        if payload_name != 'build_hash':
            print(f"  \033[91m✗ signed_payload is '{payload_name}', not 'build_hash' — "
                  f"cannot tell what was signed\033[0m")
            sys.exit(1)
        if not auth_cert or not cs_sign:
            print(f"  \033[91m✗ authority certificate or signature missing\033[0m")
            sys.exit(1)

        ok, reason = _verify_cert_signature(auth_cert, cs_sign, recorded_hash)
        if not ok:
            print(f"  \033[91m✗ counter-signature FAILED: {reason}\033[0m")
            sys.exit(1)
        print(f"  \033[92m✓ counter-signature verified over build_hash ({auth_name})\033[0m")
        countersigned = True

        if not auth_root:
            print(f"  \033[93m⚠ no root_certificate — the authority certificate is unanchored\033[0m")
        else:
            ok, reason = _verify_cert_chain(auth_cert, auth_root)
            if not ok:
                print(f"  \033[91m✗ authority certificate does not chain to the root it "
                      f"carries: {reason}\033[0m")
                sys.exit(1)
            chain_ok = True
            root_fingerprint = _cert_fingerprint(auth_root)
            print(f"  \033[92m✓ authority certificate chains to the root in this bundle\033[0m")

    # ── Trust anchor ────────────────────────────────────────────────────────
    #
    # A root carried INSIDE the artifact is not a trust anchor: whoever can
    # rewrite the countersign can rewrite the root beside it. It only means
    # something when compared with a root obtained out of band.
    pinned = False
    if trust_root:
        if not os.path.isfile(trust_root):
            print(f"\n  \033[91m✗ trust root not found: {trust_root}\033[0m")
            sys.exit(1)
        with open(trust_root, 'r') as fh:
            pinned_pem = fh.read()
        pinned_fp = _cert_fingerprint(pinned_pem)
        if not pinned_fp:
            print(f"\n  \033[91m✗ trust root is not a readable PEM certificate\033[0m")
            sys.exit(1)
        if root_fingerprint is None:
            print(f"\n  \033[91m✗ --trust-root given, but this artifact carries no "
                  f"authority root to compare it against\033[0m")
            sys.exit(1)
        if pinned_fp != root_fingerprint:
            print(f"\n  \033[91m✗ TRUST ANCHOR MISMATCH — the artifact's root is not the "
                  f"pinned one\033[0m")
            print(f"      pinned:   {pinned_fp[:24]}...")
            print(f"      artifact: {root_fingerprint[:24]}...")
            sys.exit(1)
        pinned = True

    # ── What this run actually proved ───────────────────────────────────────
    #
    # The previous ending printed "CA chain verification not configured" and
    # then "Artifact integrity OK" on the next line. The second sentence was
    # stronger than the evidence: it is cryptographic self-consistency, not
    # provenance. Say exactly which claims hold.
    proven = [
        "the bundle matches release.schema.yaml",
        "build_hash equals a recomputation over {createdBy, releasedBy, specs, validity}",
        "release.sign verifies against the issuer certificate carried in the bundle",
    ]
    if pledge_verified:
        proven.append("the developer pledge is signed over its own {createdBy, validity}")
    if pledge_binds_bundle:
        proven.append("the bundle names the developer your local pledge covers")
    if countersigned:
        proven.append("cic_countersign verifies over build_hash with the authority certificate")
    if chain_ok:
        proven.append("the authority certificate was issued by the root carried in the bundle")
    if pinned:
        proven.append("that root is byte-identical to the out-of-band root you pinned")

    unproven = [
        "the bundle does not carry the pledge it is covered by, so the developer "
        "claim rests on a file that travels separately",
    ]
    if not pledge_verified:
        unproven.append("no verified developer pledge was available locally")
    if not countersigned:
        unproven.append("no CIC counter-signature is present")
    if countersigned and not chain_ok:
        unproven.append("the authority certificate is not anchored to any root")
    if not pinned:
        unproven.append("no external trust anchor was supplied (--trust-root), so every "
                        "certificate here is self-asserted")
    if envelope_version == 1:
        unproven.append("this is a v1 envelope: the signature covers four members only, "
                        "so kind, version, timestamp and provenance are unsigned and "
                        "can be rewritten without breaking build_hash")
    else:
        proven.append("the signature covers the whole bundle — kind, version, timestamp, "
                      "manifest and provenance included")
        if not (bundle.get('provenance') or {}).get('source_commit'):
            unproven.append("no source_commit recorded, so the artifact cannot be tied "
                            "back to a tree")
        if envelope_version == 3:
            unproven.append("the artifact list is not checked here (its digests, order, paths "
                            "and the git tree of source_commit): that is "
                            "tools/release_record_conformance.py, the reference check of "
                            "docs/en/RELEASE-RECORD-CONTRACT.md")

    print(f"\n--- What this proves ---")
    for claim in proven:
        print(f"  \033[92m✓\033[0m {claim}")
    for claim in unproven:
        print(f"  \033[93m·\033[0m NOT proven: {claim}")

    if unproven and strict:
        print(f"\n  \033[91m✗ --strict: an unproven claim remains\033[0m")
        sys.exit(1)

    if pinned:
        print(f"\n  \033[92m✓ Verified against the pinned CIC trust anchor\033[0m")
    else:
        print(f"\n  \033[92m✓ Internally consistent\033[0m — signed by the certificate this "
              f"artifact carries.")
        print(f"    That is not the same as trusted. Pass --trust-root <root.pem> to check "
              f"provenance.")


def main():
    """Main entrypoint for the script."""
    if len(sys.argv) < 2:
        print("Usage: python tools/compiler.py [validate|pledge|release|verify-release <artifact>]")
        sys.exit(1)

    command = sys.argv[1]

    if command in ('--help', '-h', 'help'):
        print("Usage: python tools/compiler.py <command>")
        print("")
        print("Commands:")
        print("  validate                             Validate all schemas offline (no Vault required).")
        print("  pledge                               Generate signed developer commitment → commitment.yaml.")
        print("  release                              Build signed PrimitiveRelease bundle (requires Vault + commitment.yaml).")
        print("  verify-release <artifact> [--strict] Verify a PrimitiveRelease bundle.")
        print("                                         Default: meta_hash mismatches are warnings.")
        print("                                         --strict: meta_hash mismatch is a hard failure.")
        print("  help                                 Show this help message.")
    elif command == 'validate':
        run_validation()
        run_primitive_validation()
        run_domain_compatibility_check()
    elif command == 'pledge':
        run_pledge()
    elif command == 'release':
        run_release()
    elif command == 'verify-release':
        if len(sys.argv) < 3:
            print("Usage: python tools/compiler.py verify-release <path/to/artifact.yaml> [--strict]")
            sys.exit(1)
        strict = '--strict' in sys.argv[3:]
        trust_root = None
        rest = sys.argv[3:]
        if '--trust-root' in rest:
            i = rest.index('--trust-root')
            if i + 1 >= len(rest):
                print("--trust-root needs a path to a PEM certificate")
                sys.exit(2)
            trust_root = rest[i + 1]
        run_verify_release(sys.argv[2], strict=strict, trust_root=trust_root)
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
