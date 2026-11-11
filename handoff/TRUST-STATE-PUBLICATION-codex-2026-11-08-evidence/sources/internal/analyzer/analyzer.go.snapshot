package analyzer

import (
	"encoding/json"
	"io/fs"
	"os"
	"path/filepath"
	"strings"

	"pipeline-tool/internal/domain"
	"pipeline-tool/internal/projectfs"
)

func Detect(projectPath string) domain.ProjectInfo {
	info := domain.ProjectInfo{
		Path:         projectPath,
		Language:     "unknown",
		Framework:    "unknown",
		Type:         "unknown",
		Complexity:   "low",
		Dependencies: []string{},
		Testing:      false,
		BuildTools:   []string{},
		Deployment:   []string{},
		Structure: map[string]bool{
			"monorepo":      false,
			"microservices": false,
			"layered":       false,
			"modular":       false,
			"dockerized":    false,
		},
	}

	files := map[string]interface{}{
		"package_json":     readPackageJSON(projectPath),
		"requirements_txt": readRequirementsTxt(projectPath),
		"pom_xml":          readPomXml(projectPath),
		"go_mod":           readGoMod(projectPath),
		"composer_json":    readComposerJSON(projectPath),
		"csproj":           readCsproj(projectPath),
	}

	detection := detectLanguageAndFramework(projectPath, files)
	info.Language = detection["language"]
	info.Framework = detection["framework"]
	info.Type = detection["type"]
	info.Dependencies = extractDependencies(files)
	info.Structure = analyzeStructure(projectPath)
	info.Testing = detectTesting(projectPath, info.Language)
	info.Complexity = assessComplexity(info)
	info.BuildTools = detectBuildTools(projectPath)
	info.Deployment = detectDeployment(projectPath)

	return info
}

func GetRecommendations(info domain.ProjectInfo) []domain.Recommendation {
	var recs []domain.Recommendation

	if info.Complexity == "high" {
		recs = append(recs, domain.Recommendation{
			Type:     "complexity",
			Message:  "Project complexity is high. Consider splitting it into smaller services.",
			Priority: "high",
		})
	}

	if len(info.Dependencies) > 100 {
		recs = append(recs, domain.Recommendation{
			Type:     "dependencies",
			Message:  "Large number of dependencies. Consider reviewing and optimizing them.",
			Priority: "medium",
		})
	}

	if !info.Testing {
		recs = append(recs, domain.Recommendation{
			Type:     "testing",
			Message:  "No tests detected. Consider adding automated tests.",
			Priority: "high",
		})
	}

	return recs
}

func detectLanguageAndFramework(projectPath string, files map[string]interface{}) map[string]string {
	if files["package_json"] != nil {
		pkg, _ := files["package_json"].(map[string]interface{})
		deps := map[string]interface{}{}
		if d, ok := pkg["dependencies"].(map[string]interface{}); ok {
			deps = d
		}
		devDeps := map[string]interface{}{}
		if d, ok := pkg["devDependencies"].(map[string]interface{}); ok {
			devDeps = d
		}
		allDeps := map[string]interface{}{}
		for k, v := range deps {
			allDeps[k] = v
		}
		for k, v := range devDeps {
			allDeps[k] = v
		}

		if _, ok := allDeps["react-native"]; ok {
			return map[string]string{"language": "javascript", "framework": "react-native", "type": "mobile"}
		}
		if _, ok := allDeps["@angular/core"]; ok {
			return map[string]string{"language": "typescript", "framework": "angular", "type": "frontend"}
		}
		if _, ok := allDeps["@angular/cli"]; ok {
			return map[string]string{"language": "typescript", "framework": "angular", "type": "frontend"}
		}
		if _, ok := allDeps["react"]; ok {
			language := "javascript"
			if _, hasTS := allDeps["typescript"]; hasTS {
				language = "typescript"
			}
			return map[string]string{"language": language, "framework": "react", "type": "frontend"}
		}
		if _, ok := allDeps["react-dom"]; ok {
			language := "javascript"
			if _, hasTS := allDeps["typescript"]; hasTS {
				language = "typescript"
			}
			return map[string]string{"language": language, "framework": "react", "type": "frontend"}
		}
		if _, ok := allDeps["vue"]; ok {
			language := "javascript"
			if _, hasTS := allDeps["typescript"]; hasTS {
				language = "typescript"
			}
			return map[string]string{"language": language, "framework": "vue", "type": "frontend"}
		}
		if _, ok := allDeps["@vue/cli-service"]; ok {
			language := "javascript"
			if _, hasTS := allDeps["typescript"]; hasTS {
				language = "typescript"
			}
			return map[string]string{"language": language, "framework": "vue", "type": "frontend"}
		}
		for _, dep := range []string{"express", "koa", "fastify", "nestjs"} {
			if _, ok := allDeps[dep]; ok {
				language := "javascript"
				if _, hasTS := allDeps["typescript"]; hasTS {
					language = "typescript"
				}
				return map[string]string{"language": language, "framework": dep, "type": "backend"}
			}
		}
		if _, ok := allDeps["typescript"]; ok {
			return map[string]string{"language": "typescript", "framework": "typescript", "type": "backend"}
		}
		if _, ok := allDeps["ts-node"]; ok {
			return map[string]string{"language": "typescript", "framework": "typescript", "type": "backend"}
		}
		if name, ok := pkg["name"]; ok && name == "express" {
			return map[string]string{"language": "javascript", "framework": "express", "type": "backend"}
		}
		if keywords, ok := pkg["keywords"]; ok {
			if kws, ok := keywords.([]interface{}); ok {
				for _, kw := range kws {
					if kw == "express" {
						return map[string]string{"language": "javascript", "framework": "express", "type": "backend"}
					}
				}
			}
		}
	}

	if files["requirements_txt"] != nil || projectfs.PathExists(projectPath, "requirements.txt") || projectfs.PathExists(projectPath, "pyproject.toml") {
		return map[string]string{"language": "python", "framework": detectPythonFramework(projectPath), "type": "backend"}
	}

	if files["pom_xml"] != nil || projectfs.PathExists(projectPath, "pom.xml") || projectfs.PathExists(projectPath, "build.gradle") {
		return map[string]string{"language": "java", "framework": detectJavaFramework(projectPath), "type": "backend"}
	}

	if files["go_mod"] != nil || projectfs.PathExists(projectPath, "go.mod") {
		return map[string]string{"language": "go", "framework": detectGoFramework(projectPath), "type": "backend"}
	}

	if files["csproj"] != nil || globExists(projectPath, "*.csproj") {
		return map[string]string{"language": "csharp", "framework": detectCSharpFramework(projectPath), "type": "backend"}
	}

	if files["composer_json"] != nil || projectfs.PathExists(projectPath, "composer.json") {
		return map[string]string{"language": "php", "framework": detectPHPFramework(projectPath), "type": "backend"}
	}

	// C-эвристика — последний fallback: Makefile/CMakeLists/configure/*.c/*.h.
	// Это слабый сигнал (Makefile есть у многих экосистем), поэтому он ниже
	// точных манифестов вроде composer.json или *.csproj.
	if projectfs.PathExists(projectPath, "Makefile") || projectfs.PathExists(projectPath, "CMakeLists.txt") || projectfs.PathExists(projectPath, "configure") || globExists(projectPath, "*.c") || globExists(projectPath, "*.h") {
		return map[string]string{"language": "c", "framework": "unknown", "type": "backend"}
	}

	return map[string]string{"language": "unknown", "framework": "", "type": "unknown"}
}

func extractDependencies(files map[string]interface{}) []string {
	seen := map[string]bool{}
	var deps []string
	add := func(dep string) {
		dep = strings.TrimSpace(dep)
		if dep == "" || seen[dep] {
			return
		}
		seen[dep] = true
		deps = append(deps, dep)
	}

	if raw := files["package_json"]; raw != nil {
		if pkg, ok := raw.(map[string]interface{}); ok {
			for _, section := range []string{"dependencies", "devDependencies"} {
				if rawSection, ok := pkg[section]; ok && rawSection != nil {
					if depMap, ok := rawSection.(map[string]interface{}); ok {
						for name := range depMap {
							add(name)
						}
					}
				}
			}
		}
	}

	if raw := files["requirements_txt"]; raw != nil {
		if reqs, ok := raw.([]string); ok {
			for _, req := range reqs {
				name := req
				for _, sep := range []string{"==", ">=", "<=", "~=", "!=", ">", "<"} {
					if idx := strings.Index(name, sep); idx >= 0 {
						name = name[:idx]
						break
					}
				}
				add(name)
			}
		}
	}

	if raw := files["go_mod"]; raw != nil {
		if goMod, ok := raw.(string); ok {
			inRequireBlock := false
			for _, line := range strings.Split(goMod, "\n") {
				line = strings.TrimSpace(line)
				if line == "" || strings.HasPrefix(line, "//") {
					continue
				}
				if inRequireBlock {
					if line == ")" {
						inRequireBlock = false
						continue
					}
					fields := strings.Fields(line)
					if len(fields) > 0 {
						add(fields[0])
					}
					continue
				}
				if strings.HasPrefix(line, "require ") {
					requireLine := strings.TrimSpace(strings.TrimPrefix(line, "require "))
					if requireLine == "(" {
						inRequireBlock = true
						continue
					}
					fields := strings.Fields(requireLine)
					if len(fields) > 0 {
						add(fields[0])
					}
				}
			}
		}
	}

	if raw := files["composer_json"]; raw != nil {
		if composer, ok := raw.(map[string]interface{}); ok {
			if req, ok := composer["require"].(map[string]interface{}); ok {
				for name := range req {
					add(name)
				}
			}
		}
	}

	return deps
}

func analyzeStructure(projectPath string) map[string]bool {
	structure := map[string]bool{
		"monorepo":      false,
		"microservices": false,
		"layered":       false,
		"modular":       false,
		"dockerized":    false,
	}

	if projectfs.PathExists(projectPath, "lerna.json") || projectfs.PathExists(projectPath, "nx.json") || projectfs.PathExists(projectPath, "rush.json") {
		structure["monorepo"] = true
	}
	if hasJavaScriptWorkspaces(projectPath) || projectfs.PathExists(projectPath, "pnpm-workspace.yaml") || projectfs.PathExists(projectPath, "pnpm-workspace.yml") {
		structure["monorepo"] = true
	}
	if projectfs.PathExists(projectPath, "services") || projectfs.PathExists(projectPath, "microservices") || hasMultipleServiceDirectories(projectPath) {
		structure["microservices"] = true
	}
	if projectfs.PathExists(projectPath, "Dockerfile") || projectfs.PathExists(projectPath, "docker-compose.yml") || projectfs.PathExists(projectPath, "docker-compose.yaml") {
		structure["dockerized"] = true
	}

	return structure
}

func assessComplexity(info domain.ProjectInfo) string {
	score := 0
	if len(info.Dependencies) > 50 {
		score += 2
	} else if len(info.Dependencies) > 20 {
		score += 1
	}
	if info.Structure["monorepo"] {
		score += 2
	}
	if info.Structure["microservices"] {
		score += 2
	}
	if !info.Testing {
		score += 1
	}
	if score >= 5 {
		return "high"
	}
	if score >= 3 {
		return "medium"
	}
	return "low"
}

func detectTesting(projectPath string, language string) bool {
	if projectfs.HasPackageScript(projectPath, "test") || hasAutomationTarget(projectPath, "test") {
		return true
	}

	testPatterns := map[string][]string{
		"javascript": {"*.test.js", "*.spec.js"},
		"typescript": {"*.test.ts", "*.spec.ts"},
		"python":     {"*_test.py", "test_*.py"},
		"java":       {"*Test.java"},
		"go":         {"*_test.go"},
		"csharp":     {"*Test.cs"},
	}

	patterns, ok := testPatterns[language]
	if !ok {
		patterns = testPatterns["javascript"]
	}

	found := false
	filepath.WalkDir(projectPath, func(path string, d fs.DirEntry, err error) error {
		if err != nil || found {
			return nil
		}
		for _, pattern := range patterns {
			matched, _ := filepath.Match(pattern, d.Name())
			if matched {
				found = true
				return nil
			}
		}
		if d.IsDir() && (d.Name() == "tests" || d.Name() == "__tests__" || d.Name() == "test" || d.Name() == "Tests") {
			found = true
		}
		return nil
	})

	return found
}

func detectBuildTools(projectPath string) []string {
	tools := []string{}
	if projectfs.PathExists(projectPath, "webpack.config.js") {
		tools = append(tools, "webpack")
	}
	if projectfs.PathExists(projectPath, "vite.config.js") {
		tools = append(tools, "vite")
	}
	if projectfs.PathExists(projectPath, "Dockerfile") {
		tools = append(tools, "docker")
	}
	if projectfs.PathExists(projectPath, "Makefile") {
		tools = append(tools, "make")
	}
	if projectfs.PathExists(projectPath, "Taskfile.yml") || projectfs.PathExists(projectPath, "Taskfile.yaml") {
		tools = append(tools, "task")
	}
	if projectfs.PathExists(projectPath, "justfile") || projectfs.PathExists(projectPath, ".justfile") {
		tools = append(tools, "just")
	}
	return tools
}

func detectDeployment(projectPath string) []string {
	strategies := []string{}
	if projectfs.PathExists(projectPath, "skaffold.yaml") || projectfs.PathExists(projectPath, "skaffold.yml") {
		strategies = append(strategies, "skaffold")
	}
	if projectfs.HasHelmChart(projectPath) {
		strategies = append(strategies, "helm")
	}
	if projectfs.HasKustomize(projectPath) {
		strategies = append(strategies, "kustomize")
	}
	if projectfs.PathExists(projectPath, "Dockerfile") {
		strategies = append(strategies, "docker")
	}
	if projectfs.PathExists(projectPath, "docker-compose.yml") || projectfs.PathExists(projectPath, "docker-compose.yaml") {
		strategies = append(strategies, "docker-compose")
	}
	if projectfs.PathExists(projectPath, "k8s") || projectfs.PathExists(projectPath, "kubernetes") {
		strategies = append(strategies, "kubernetes")
	}
	return strategies
}

func hasJavaScriptWorkspaces(projectPath string) bool {
	raw := readPackageJSON(projectPath)
	if raw == nil {
		return false
	}
	pkg, ok := raw.(map[string]interface{})
	if !ok || pkg == nil {
		return false
	}
	workspaces, ok := pkg["workspaces"]
	if !ok || workspaces == nil {
		return false
	}
	switch v := workspaces.(type) {
	case []interface{}:
		return len(v) > 0
	case map[string]interface{}:
		if packages, ok := v["packages"].([]interface{}); ok && len(packages) > 0 {
			return true
		}
		return len(v) > 0
	default:
		return false
	}
}

func hasMultipleServiceDirectories(projectPath string) bool {
	entries, err := os.ReadDir(projectPath)
	if err != nil {
		return false
	}

	serviceDirs := 0
	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}

		name := strings.ToLower(entry.Name())
		if strings.HasSuffix(name, "-service") || strings.HasSuffix(name, "-server") || strings.Contains(name, "api-gateway") {
			serviceDirs++
		}
	}

	return serviceDirs >= 2
}

func readPackageJSON(projectPath string) interface{} {
	data, err := os.ReadFile(filepath.Join(projectPath, "package.json"))
	if err != nil {
		return nil
	}
	var pkg map[string]interface{}
	if json.Unmarshal(data, &pkg) != nil {
		return nil
	}
	return pkg
}

func readRequirementsTxt(projectPath string) interface{} {
	data, err := os.ReadFile(filepath.Join(projectPath, "requirements.txt"))
	if err != nil {
		return nil
	}
	lines := strings.Split(string(data), "\n")
	var result []string
	for _, line := range lines {
		line = strings.TrimSpace(line)
		if line != "" && !strings.HasPrefix(line, "#") {
			result = append(result, line)
		}
	}
	if len(result) == 0 {
		return nil
	}
	return result
}

func readPomXml(projectPath string) interface{} {
	data, err := os.ReadFile(filepath.Join(projectPath, "pom.xml"))
	if err != nil {
		return nil
	}
	return string(data)
}

func readGoMod(projectPath string) interface{} {
	data, err := os.ReadFile(filepath.Join(projectPath, "go.mod"))
	if err != nil {
		return nil
	}
	return string(data)
}

func readComposerJSON(projectPath string) interface{} {
	data, err := os.ReadFile(filepath.Join(projectPath, "composer.json"))
	if err != nil {
		return nil
	}
	var composer map[string]interface{}
	if json.Unmarshal(data, &composer) != nil {
		return nil
	}
	return composer
}

func readCsproj(projectPath string) interface{} {
	matches, err := filepath.Glob(filepath.Join(projectPath, "*.csproj"))
	if err != nil || len(matches) == 0 {
		return nil
	}
	data, err := os.ReadFile(matches[0])
	if err != nil {
		return nil
	}
	return string(data)
}

func detectPythonFramework(projectPath string) string {
	if projectfs.PathExists(projectPath, "manage.py") {
		return "django"
	}
	if projectfs.PathExists(projectPath, "app.py") {
		return "flask"
	}
	if projectfs.PathExists(projectPath, "main.py") {
		return "fastapi"
	}
	data, err := os.ReadFile(filepath.Join(projectPath, "pyproject.toml"))
	if err == nil {
		content := strings.ToLower(string(data))
		if strings.Contains(content, "django") {
			return "django"
		}
		if strings.Contains(content, "flask") {
			return "flask"
		}
		if strings.Contains(content, "fastapi") {
			return "fastapi"
		}
	}
	return "unknown"
}

func detectJavaFramework(projectPath string) string {
	if globExists(projectPath, "src/main/java/*/Application.java") || globExists(projectPath, "src/main/java/*/*/Application.java") || globExists(projectPath, "src/main/java/*/*/*/Application.java") {
		return "spring-boot"
	}
	data, err := os.ReadFile(filepath.Join(projectPath, "pom.xml"))
	if err == nil {
		content := strings.ToLower(string(data))
		if strings.Contains(content, "spring-boot") || strings.Contains(content, "springframework") || strings.Contains(content, "spring-cloud") {
			return "spring-boot"
		}
	}
	data, err = os.ReadFile(filepath.Join(projectPath, "build.gradle"))
	if err == nil {
		content := strings.ToLower(string(data))
		if strings.Contains(content, "spring-boot") || strings.Contains(content, "springframework") {
			return "spring-boot"
		}
	}
	return "unknown"
}

func detectGoFramework(projectPath string) string {
	data, err := os.ReadFile(filepath.Join(projectPath, "go.mod"))
	if err != nil {
		return "unknown"
	}
	goMod := string(data)
	if strings.Contains(goMod, "gin-gonic/gin") {
		return "gin"
	}
	if strings.Contains(goMod, "labstack/echo") {
		return "echo"
	}
	if strings.Contains(goMod, "gofiber/fiber") {
		return "fiber"
	}
	return "unknown"
}

func detectCSharpFramework(projectPath string) string {
	if projectfs.PathExists(projectPath, "Startup.cs") {
		return "aspnet-core"
	}
	return "unknown"
}

func detectPHPFramework(projectPath string) string {
	if projectfs.PathExists(projectPath, "artisan") {
		return "laravel"
	}
	raw := readComposerJSON(projectPath)
	if raw != nil {
		composer, _ := raw.(map[string]interface{})
		if composer != nil {
			if req, ok := composer["require"]; ok {
				if reqMap, ok := req.(map[string]interface{}); ok {
					if _, ok := reqMap["symfony/symfony"]; ok {
						return "symfony"
					}
				}
			}
		}
	}
	return "unknown"
}

func hasAutomationTarget(projectPath, target string) bool {
	return projectfs.DetectAutomationTool(projectPath, target) != ""
}

func globExists(projectPath, pattern string) bool {
	matches, err := filepath.Glob(filepath.Join(projectPath, pattern))
	if err == nil && len(matches) > 0 {
		return true
	}
	if strings.Contains(pattern, "**") {
		found := false
		simplePattern := strings.ReplaceAll(pattern, "**/", "")
		filepath.WalkDir(projectPath, func(path string, d fs.DirEntry, err error) error {
			if err != nil || found {
				return nil
			}
			matched, _ := filepath.Match(simplePattern, d.Name())
			if matched {
				found = true
			}
			return nil
		})
		return found
	}
	return false
}
