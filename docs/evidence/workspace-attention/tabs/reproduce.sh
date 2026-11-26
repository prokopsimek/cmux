#!/bin/sh
# Run on macOS with Xcode and an interactive desktop session. The test window is offscreen.
set -eu
proof_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
fixture_dir=$(mktemp -d)
printf 'Fixture and compiler output: %s\n' "$fixture_dir"
cd "$fixture_dir"
cmux_rev=00bc687cada06130bcdd5bb21698f187d4e2ccf8
bonsplit_rev=180a56bccd620b65ad6a7a928654955329957a03
curl -fsSL "https://codeload.github.com/XanderPSON/bonsplit/tar.gz/$bonsplit_rev" -o bonsplit.tar.gz
echo '6f57aa00b36bd1d129b5593a1c219385f2c64156beae71369738308e96813dde  bonsplit.tar.gz' | shasum -a 256 --check --status
tar -xzf bonsplit.tar.gz
mv "bonsplit-$bonsplit_rev" bonsplit
cp "$proof_dir/ForkSplitTests.swift" "$proof_dir/ForkOrderTests.swift" bonsplit/Tests/BonsplitTests/
for file in TabAgentStatusIndicator.swift Workspace.swift Sidebar/SidebarCompactStatusGlyph.swift; do
  curl -fsSL "https://raw.githubusercontent.com/manaflow-ai/cmux/$cmux_rev/Sources/$file" -o "$(basename "$file")"
done
cp TabAgentStatusIndicator.swift bonsplit/Tests/BonsplitTests/
python3 - <<'PY'
from pathlib import Path
src = Path('Workspace.swift').read_text()
start = src.index('    func syncAgentStatusIndicatorsForAllPanels() {')
end = src.index('\n    }', start) + 6
method = src[start:end]
color = next(line for line in Path('SidebarCompactStatusGlyph.swift').read_text().splitlines()
             if 'static let needsInputColor' in line)
Path('bonsplit/Tests/BonsplitTests/FixtureWorkspace.swift').write_text('''
import AppKit
import Bonsplit
import SwiftUI

enum AgentHibernationLifecycleState { case unknown, idle, running, needsInput, backgroundWorkPending }
enum SidebarCompactStatusGlyph {
''' + color + '''
}

@MainActor final class FixtureWorkspace {
    let bonsplitController = BonsplitController()
    var panels: [UUID: TabID] = [:]
    var agentLifecycleStatesByPanelId: [UUID: [String: AgentHibernationLifecycleState]] = [:]
    func surfaceIdFromPanelId(_ id: UUID) -> TabID? { panels[id] }
''' + method + '\n}\n')
PY
env -u CMUX_SOCKET_PATH -u CMUX_WORKSPACE_ID -u CMUX_SURFACE_ID \
  PROOF_PNG="$fixture_dir/split.png" swift test --package-path bonsplit --scratch-path .build-bonsplit \
  -j 4 --filter 'ForkOrderTests|ForkSplitTests|TabStatusIndicatorTests'
printf 'Offscreen Bonsplit render: %s/split.png\n' "$fixture_dir"
