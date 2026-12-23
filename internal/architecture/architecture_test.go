package architecture_test

import (
	"fmt"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

const module = "pipeline-tool/"

// TestPackageBoundaries checks production dependencies and test isolation across
// the repository, without loading dependencies or ignoring build-tagged files.
// Integration fixtures may compose NeGNU SHUE adapters. Unclassified paths fail even
// in tests. The guard lives outside frozen internal/aprime inventories.
func TestPackageBoundaries(t *testing.T) {
	root, err := filepath.Abs(filepath.Join("..", ".."))
	if err != nil {
		t.Fatal(err)
	}
	mod, err := os.ReadFile(filepath.Join(root, "go.mod"))
	if err != nil || !strings.HasPrefix(string(mod), "module pipeline-tool\n") {
		t.Fatalf("repository root not found: %v", err)
	}
	err = filepath.WalkDir(root, func(path string, entry fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		rel, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		rel = filepath.ToSlash(rel)
		if entry.IsDir() {
			if rel != "." && !strings.Contains(rel, "/") && rel != "internal" && rel != "cmd" && rel != "conformance" {
				return filepath.SkipDir
			}
			if entry.Name() == "vendor" || entry.Name() == "testdata" || strings.HasPrefix(entry.Name(), ".") && rel != "." {
				return filepath.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(rel, ".go") {
			return nil
		}
		layer := layerOf(filepath.ToSlash(filepath.Dir(rel)))
		if layer == "" {
			t.Errorf("%s: unclassified package; update the architecture policy explicitly", rel)
			return nil
		}
		files := token.NewFileSet()
		parsed, err := parser.ParseFile(files, path, nil, parser.ImportsOnly)
		if err != nil {
			return err
		}
		isTest := strings.HasSuffix(rel, "_test.go")
		for _, spec := range parsed.Imports {
			dependency, err := strconv.Unquote(spec.Path.Value)
			if err != nil {
				return err
			}
			if err := checkImport(filepath.ToSlash(filepath.Dir(rel)), layer, dependency, isTest); err != nil {
				t.Errorf("%s: %v", files.Position(spec.Pos()), err)
			}
		}
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
}

func within(path, prefix string) bool {
	return path == prefix || strings.HasPrefix(path, prefix+"/")
}

func layerOf(path string) string {
	switch {
	case path == "cmd/negnu/vault":
		return "vault"
	case within(path, "internal/architecture"):
		return "check"
	case within(path, "internal/aprime/application"):
		return "application"
	case within(path, "internal/adapters"), within(path, "internal/aprime/adapters"):
		return "adapter"
	case within(path, "internal/aprime/bootstrap"), path == "cmd/negnu", strings.HasPrefix(path, "cmd/aprime-"):
		return "composition"
	case within(path, "conformance"):
		return "fixture"
	}
	for _, name := range []string{"attempt", "effect", "plan", "target", "coordination", "evidence", "intake", "operation"} {
		if within(path, "internal/aprime/"+name) {
			return "domain"
		}
	}
	return ""
}

func checkImport(source, layer, dependency string, isTest bool) error {
	deny := func() error { return fmt.Errorf("%s must not import %s", layer, dependency) }
	// The offline signer must not depend on the database, network or application.
	if layer == "vault" {
		switch dependency {
		case "crypto/ed25519", "crypto/rand", "encoding/hex", "encoding/json",
			"errors", "fmt", "io", "os", "os/signal", "path/filepath", "strings", "syscall", "time":
			return nil
		case "testing", "bytes":
			if isTest {
				return nil
			}
		}
		return deny()
	}
	if strings.HasPrefix(dependency, module) {
		destination := strings.TrimPrefix(dependency, module)
		target := layerOf(destination)
		if target == "" {
			return deny()
		}
		if target == "check" {
			return deny()
		}
		if isTest || layer == "fixture" {
			return nil
		}
		switch layer {
		case "domain":
			if target == "domain" {
				return nil
			}
		case "application":
			if target == "domain" || target == "application" {
				return nil
			}
		case "adapter":
			if target == "domain" || target == "application" || target == "adapter" && adapterBridge(source, destination) {
				return nil
			}
		case "composition":
			if target == "domain" || target == "application" || target == "adapter" || target == "composition" {
				return nil
			}
		}
		return deny()
	}
	if (layer == "domain" || layer == "application") && !isTest {
		// ARC-01: stdlib also contains filesystem, logging, randomness and
		// dynamic-loading entry points. New core dependencies require review.
		switch dependency {
		case "context", "errors", "fmt", "math", "regexp", "slices", "strings", "time":
			return nil
		default:
			return deny()
		}
	}
	if layer == "adapter" && !isTest && strings.Contains(strings.Split(dependency, "/")[0], ".") {
		if source == "internal/aprime/adapters/outcomehybrid" && dependency == "github.com/cloudflare/circl/sign/mldsa/mldsa44" {
			return nil
		}
		if source == "internal/aprime/adapters/secureworkload" {
			switch dependency {
			case "k8s.io/apimachinery/pkg/apis/meta/v1/unstructured", "k8s.io/apimachinery/pkg/runtime/schema",
				"k8s.io/apimachinery/pkg/util/validation", "sigs.k8s.io/controller-runtime/pkg/builder",
				"sigs.k8s.io/controller-runtime/pkg/client", "sigs.k8s.io/controller-runtime/pkg/manager",
				"sigs.k8s.io/controller-runtime/pkg/reconcile", "sigs.k8s.io/controller-runtime/pkg/event",
				"sigs.k8s.io/controller-runtime/pkg/handler", "sigs.k8s.io/controller-runtime/pkg/source":
				return nil
			}
		}
		if (source == "internal/aprime/adapters/observationstore" || source == "internal/aprime/adapters/releasestore" || source == "internal/aprime/adapters/executorstore" || source == "internal/aprime/adapters/floorstore" || source == "internal/aprime/adapters/policyheadstore" || source == "internal/aprime/adapters/dispatchfencestore") && dependency == "github.com/jackc/pgx/v5" {
			return nil
		}
		return deny()
	}
	return nil
}

// adapterBridge permits shared wire codecs and the existing capability bridge,
// rather than allowing arbitrary infrastructure coupling. New bridges require
// an explicit policy change alongside their actual consumer.
func adapterBridge(source, destination string) bool {
	if source == "internal/aprime/adapters/outcomehybrid" && destination == "internal/aprime/adapters/dsse" {
		return true
	}
	// The fixed Tor route shares SOCKS framing and a pinned dial with
	// Kubernetes transports and the public feed client.
	if destination == "internal/aprime/adapters/torroute" && (source == "internal/aprime/adapters/kubeobserve" || source == "internal/aprime/adapters/kubesession" || source == "internal/aprime/adapters/kubemutate" || source == "internal/aprime/adapters/truststatehttp") {
		return true
	}
	if source == "internal/aprime/adapters/policyheadstore" && destination == "internal/aprime/adapters/executorpolicyfile" {
		return true
	}
	// The platform assertion backend shares only the existing exact DSSE and
	// closed JSON primitives; it has no session, policy-file or DB capability.
	if source == "internal/aprime/adapters/platformcrypto" && (destination == "internal/aprime/adapters/dsse" || destination == "internal/aprime/adapters/strictjson") {
		return true
	}
	if source == "internal/aprime/adapters/trustcheckpointfile" && destination == "internal/aprime/adapters/strictjson" {
		return true
	}
	if source == "internal/aprime/adapters/truststatecrypto" && destination == "internal/aprime/adapters/dsse" {
		return true
	}
	if source == "internal/aprime/adapters/truststatefile" && destination == "internal/aprime/adapters/strictjson" {
		return true
	}
	if source == "internal/aprime/adapters/outcomekms" && destination == "internal/aprime/adapters/dsse" {
		return true
	}
	if source == "internal/aprime/adapters/outcomecrypto" && (destination == "internal/aprime/adapters/dsse" || destination == "internal/aprime/adapters/strictjson") {
		return true
	}
	if source == "internal/aprime/adapters/outcomecodec" && (destination == "internal/aprime/adapters/dsse" || destination == "internal/aprime/adapters/strictjson") {
		return true
	}
	// The unsigned outcome encoder reuses the exact retained Create validator.
	if source == "internal/aprime/adapters/outcomecodec" && destination == "internal/aprime/adapters/executorcodec" {
		return true
	}
	if source == "internal/aprime/adapters/observationprojection" && (destination == "internal/aprime/adapters/dsse" || destination == "internal/aprime/adapters/executorcodec" || destination == "internal/aprime/adapters/kubeobserve") {
		return true
	}
	if source == "internal/aprime/adapters/strictjson" && destination == "internal/aprime/adapters/dsse" {
		return true
	}
	if (source == "internal/aprime/adapters/kubesession" || source == "internal/aprime/adapters/i2proute") && destination == "internal/aprime/adapters/securetls" {
		return true
	}
	// I2P capture seals the existing SAM route and its TLS metadata to one session.
	if (source == "internal/aprime/adapters/kubesession" || source == "internal/aprime/adapters/kubeobserve") && destination == "internal/aprime/adapters/i2proute" {
		return true
	}
	// The public feed client reuses the captured SAM/TLS stream and owns no workload or database capability.
	if source == "internal/aprime/adapters/truststatehttp" && destination == "internal/aprime/adapters/i2proute" {
		return true
	}
	if source == "internal/aprime/adapters/kubemutate" && destination == "internal/aprime/adapters/kubesession" {
		return true
	}
	if source == "internal/aprime/adapters/executorpolicyfile" && (destination == "internal/aprime/adapters/dsse" || destination == "internal/aprime/adapters/strictjson" || destination == "internal/aprime/adapters/kubesession" || destination == "internal/aprime/adapters/executorpolicy" || destination == "internal/aprime/adapters/platformcrypto") {
		return true
	}
	if source == "internal/aprime/adapters/executorpolicy" && (destination == "internal/aprime/adapters/dsse" || destination == "internal/aprime/adapters/executorcodec" || destination == "internal/aprime/adapters/releasecrypto") {
		return true
	}
	if source == "internal/aprime/adapters/executorcodec" && destination == "internal/aprime/adapters/dsse" {
		return true
	}
	if source == "internal/aprime/adapters/kubemutate" && (destination == "internal/aprime/adapters/securetls" || destination == "internal/aprime/adapters/executorcodec") {
		return true
	}
	// Observation and release wire backends reuse the accepted DSSE primitive.
	if ((source == "internal/aprime/adapters/observationcrypto" || source == "internal/aprime/adapters/releasecrypto") && destination == "internal/aprime/adapters/dsse") || (source == "internal/aprime/adapters/kubeobserve" && destination == "internal/aprime/adapters/securetls") {
		return true
	}
	for _, base := range []string{"internal/adapters/postgresql/", "internal/aprime/adapters/postgresql/"} {
		if within(destination, base+"finalizationcodec") || within(destination, base+"codec") {
			return true
		}
		if source == base+"uncertaintyport" && destination == base+"uncertaintywriter" {
			return true
		}
	}
	return false
}
