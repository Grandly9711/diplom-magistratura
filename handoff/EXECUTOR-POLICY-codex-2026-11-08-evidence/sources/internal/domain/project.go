package domain

type ProjectInfo struct {
	Path         string          `json:"path"`
	Language     string          `json:"language"`
	Framework    string          `json:"framework"`
	Type         string          `json:"type"`
	Structure    map[string]bool `json:"structure"`
	Complexity   string          `json:"complexity"`
	Dependencies []string        `json:"dependencies"`
	Testing      bool            `json:"testing"`
	BuildTools   []string        `json:"build_tools"`
	Deployment   []string        `json:"deployment"`
}

type Recommendation struct {
	Type     string `json:"type"`
	Message  string `json:"message"`
	Priority string `json:"priority"`
}
