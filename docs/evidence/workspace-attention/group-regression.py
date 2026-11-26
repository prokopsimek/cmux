"""Exercise cmux's workspace-create execution preparation. Run with python3 [path to Swift source]."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

REV = "ed757955b2c6e7b4ac41e763c3e541bad07fdbad"
SOURCE = "Sources/TerminalController+WorkspaceCreateExecutionPreparation.swift"
HASH = "19d6bc4de06cc7a83ab4d2e19bdb68aaa27ec44c8579c13bcc36f10694615932"
ADAPTERS = """
import Foundation

struct Workspace {
    enum CustomTitleSource { case auto, user }
    let id: UUID
    let groupId: UUID?
    var panels: [UUID: Bool] { [id: true] }
    func containsDockPanel(_ id: UUID) -> Bool { false }
    func controlSurfaceTarget(for surfaceID: UUID) -> UUID? {
        return surfaceID == id || (self.id == caller.id && surfaceID == projectedSurface) ? surfaceID : nil
    }
    static func sanitizedWorkspaceEnvironment(_ input: [String: String]) -> [String: String] { input }
}
struct Group { let id: UUID }
struct TabManager {
    let tabs: [Workspace]
    let selectedWorkspace: Workspace
    let workspaceGroups: [Group]
}
struct WorkspaceCreatePreparation { let tabManager: TabManager }
struct CmuxLayoutNode: Codable {}
enum WorkspaceInitialCommandLoginShell { static func wrap(_ command: String) -> String { command } }
enum WorkspaceGroupNewPlacement: String {
    case top, end, afterCurrent
    init?(rawString: String?) {
        guard let value = rawString else { return nil }
        self.init(rawValue: value)
    }
}
enum V2CallResult { case err(code: String, message: String, data: [String: Any]?) }
struct AppDelegate { static func isWindowDockRoutingId(_ id: UUID) -> Bool { false } }
struct Localization { let invalidReferenceWorkspace = "invalid reference"; let invalidWorkspaceRef = "invalid workspace"; let workspaceNotFound = "Workspace not found" }
func controlWorkspaceStrings() -> Localization { Localization() }
func controlWorkspaceGroupStrings() -> Localization { Localization() }
func v2MainSync<T>(_ body: () -> T) -> T { body() }
func v2RawString(_ p: [String: Any], _ k: String) -> String? { p[k] as? String }
func v2StringMap(_ p: [String: Any], _ k: String) -> [String: String]? { p[k] as? [String: String] }
func v2Bool(_ p: [String: Any], _ k: String) -> Bool? { p[k] as? Bool }
func v2HasNonNullParam(_ p: [String: Any], _ k: String) -> Bool { p[k] != nil && !(p[k] is NSNull) }
func v2UUID(_ p: [String: Any], _ k: String) -> UUID? {
    (p[k] as? String).flatMap { UUID(uuidString: $0) }
}
func v2FocusAllowed(requested: Bool) -> Bool { requested }
func controlSurfaceNotFoundMessage() -> String { "Surface not found" }
func workspaceGroupPlacement(for group: Group, in manager: TabManager) -> WorkspaceGroupNewPlacement { .end }
struct TerminalController { static func v2ExpandedWorkingDirectory(_ cwd: String) -> String? { cwd } }
"""

CASES = """
let callerGroup = UUID()
let focusedGroup = UUID()
let caller = Workspace(id: UUID(), groupId: callerGroup)
let focused = Workspace(id: UUID(), groupId: focusedGroup)
let loose = Workspace(id: UUID(), groupId: nil)
let context = WorkspaceCreatePreparation(tabManager: TabManager(
    tabs: [caller, focused, loose],
    selectedWorkspace: focused,
    workspaceGroups: [Group(id: callerGroup), Group(id: focusedGroup)]
))
let projectedSurface = UUID()
let fixtureSurface = caller.id.uuidString
let callerParams: [String: Any] = ["workspace_id": caller.id.uuidString, "surface_id": fixtureSurface, "focus": false]

func check(_ label: String, _ params: [String: Any], group: UUID? = nil,
           error: String? = nil, reference: UUID? = nil) {
    let outcome = TerminalController().v2PrepareWorkspaceCreateExecution(
        params: params, preparation: context, workingDirectory: nil
    )
    switch outcome {
    case .ready(let execution):
        guard error == nil && execution.groupID == group && execution.groupReferenceWorkspaceID == reference && !execution.shouldFocus && (!label.hasPrefix("honor group") || execution.groupPlacement == .end) else { print("FAIL", label, "group/reference/focus mismatch"); exit(1) }
        print(label, "=> prepared group", group == nil ? "nil" : (group == callerGroup ? "A" : "B"))
    case .failure(.err(let code, _, _)):
        precondition(code == error, label)
        print(label, "=>", code)
    }
}

func with(_ params: [String: Any], _ additions: [String: Any]) -> [String: Any] {
    params.merging(additions) { _, new in new }
}

check("caller in A, B selected, no explicit group", callerParams, group: callerGroup, reference: caller.id)
check("caller in A, B selected, explicit group A", with(callerParams, ["group_id": callerGroup.uuidString]), group: callerGroup)
check("caller in A, B selected, explicit group B", with(callerParams, ["group_id": focusedGroup.uuidString]), group: focusedGroup)
check("ungrouped caller, B selected", ["workspace_id": loose.id.uuidString, "surface_id": loose.id.uuidString])
check("no caller, B selected", [:])
check("explicit group A after originating workspace", with(callerParams, ["group_id": callerGroup.uuidString,
      "group_placement": "afterCurrent", "group_reference_workspace_id": caller.id.uuidString]), group: callerGroup, reference: caller.id)
check("caller in A, reference but no group", with(callerParams, ["group_reference_workspace_id": caller.id.uuidString]), error: "invalid_params")
check("honor group placement preference", callerParams, group: callerGroup, reference: caller.id)
check("missing surface", with(callerParams, ["surface_id": UUID().uuidString]), error: "not_found")
check("projected tmux surface", with(callerParams, ["surface_id": projectedSurface.uuidString]), group: callerGroup, reference: caller.id)
check("moved surface", with(callerParams, ["surface_id": focused.id.uuidString]), error: "not_found")
check("stale origin", ["workspace_id": UUID().uuidString], error: "not_found")
check("explicit window", with(callerParams, ["window_id": UUID().uuidString]))
check("explicit nonexistent group", with(callerParams, ["group_id": UUID().uuidString]), error: "not_found")
"""

if len(sys.argv) == 2:
    source = Path(sys.argv[1]).read_bytes()
else:
    source = urlopen(f"https://raw.githubusercontent.com/manaflow-ai/cmux/{REV}/{SOURCE}", timeout=20).read()
if len(sys.argv) != 2 and hashlib.sha256(source).hexdigest() != HASH:
    raise SystemExit("Source SHA-256 differs from the verified revision")

with tempfile.TemporaryDirectory() as temp:
    scratch = Path(temp)
    # Keep the complete preparation logic, replacing the imported settings module
    # with fixture types. JS, the socket, the GUI and TabManager insertion do not run.
    swift = scratch / "main.swift"
    swift.write_text(ADAPTERS + source.decode().replace("import CmuxSettings\n", "") + CASES)
    binary = scratch / "group-decision"
    subprocess.run(["swiftc", "-module-cache-path", str(scratch/"cache"), str(swift), "-o", str(binary)], check=True)
    subprocess.run([binary], check=True)
