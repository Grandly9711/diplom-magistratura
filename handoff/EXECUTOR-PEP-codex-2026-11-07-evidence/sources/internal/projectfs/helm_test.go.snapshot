package projectfs

import (
	"path/filepath"
	"testing"
)

func TestHelmChartDirLiteralRootAndDeterministicPriority(t *testing.T) {
	root := filepath.Join(t.TempDir(), "project[1]*?")
	if _, ok := HelmChartDir(root); ok {
		t.Fatal("missing chart detected")
	}
	writeFile(t, root, "charts/z-chart/Chart.yaml", "name: z\n")
	writeFile(t, root, "charts/a chart/Chart.yaml", "name: a\n")
	assertChart := func(want string) {
		t.Helper()
		got, ok := HelmChartDir(root)
		if !ok || got != want || !HasHelmChart(root) {
			t.Fatalf("got %q, %v; want %q", got, ok, want)
		}
	}
	assertChart("./charts/a chart")
	writeFile(t, root, "chart/Chart.yaml", "name: chart\n")
	assertChart("./chart")
	writeFile(t, root, "helm/Chart.yaml", "name: helm\n")
	assertChart("./helm")
	writeFile(t, root, "Chart.yaml", "name: root\n")
	assertChart(".")
}
