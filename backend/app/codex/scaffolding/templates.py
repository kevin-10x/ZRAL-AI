from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class ProjectTemplate:
    name: str
    description: str
    files: Mapping[str, str]
    dependencies: Mapping[str, str]
    dev_dependencies: Mapping[str, str]
    scripts: Mapping[str, str]


def _immutable(values: dict[str, str]) -> Mapping[str, str]:
    return MappingProxyType(values)


_WEB_FILES = {
    ".gitignore": "node_modules/\ndist/\n.env\n",
    "index.html": """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Zral application</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
""",
    "src/App.tsx": """export function App() {
  return (
    <main>
      <h1>Welcome to your Zral project</h1>
      <p>Start building from this generated scaffold.</p>
    </main>
  );
}
""",
    "src/main.tsx": """import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
""",
    "tsconfig.json": """{
  "compilerOptions": {
    "target": "ES2022",
    "useDefineForClassFields": true,
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "Bundler",
    "allowImportingTsExtensions": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true
  },
  "include": ["src"]
}
""",
    "vite.config.ts": """import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
});
""",
    "README.md": """# Zral web application

Generated as a starter scaffold. Install dependencies with `npm install`,
then run `npm run dev`. The generated code has not been built, tested, or
approved.
""",
}

_API_FILES = {
    ".gitignore": "node_modules/\ndist/\n.env\n",
    "src/server.ts": """import { createServer } from "node:http";

const port = Number(process.env.PORT ?? 3001);

const server = createServer((request, response) => {
  if (request.url === "/health" || request.url === "/api/health") {
    response.writeHead(200, { "content-type": "application/json" });
    response.end(JSON.stringify({ status: "ok" }));
    return;
  }

  response.writeHead(404, { "content-type": "application/json" });
  response.end(JSON.stringify({ error: "Not found" }));
});

server.listen(port, () => {
  console.log(`API listening on http://localhost:${port}`);
});
""",
    "tsconfig.json": """{
  "compilerOptions": {
    "target": "ES2022",
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "rootDir": "src",
    "outDir": "dist",
    "strict": true,
    "skipLibCheck": true,
    "types": ["node"]
  },
  "include": ["src/**/*.ts"]
}
""",
    "README.md": """# Zral API service

Generated as a minimal Node.js HTTP service using built-in modules.
Install dependencies with `npm install`, build with `npm run build`, and
start with `npm start`. The generated code has not been built, tested, or
approved.
""",
}

_FULLSTACK_FILES = {
    **_WEB_FILES,
    "src/server.ts": _API_FILES["src/server.ts"],
    "tsconfig.api.json": """{
  "compilerOptions": {
    "target": "ES2022",
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "rootDir": "src",
    "outDir": "dist/api",
    "strict": true,
    "skipLibCheck": true,
    "types": ["node"]
  },
  "include": ["src/server.ts"]
}
""",
    "vite.config.ts": """import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://localhost:3001",
    },
  },
});
""",
    "src/App.tsx": """export function App() {
  return (
    <main>
      <h1>Welcome to your Zral full-stack project</h1>
      <p>The web app and API are scaffolded separately.</p>
    </main>
  );
}
""",
    "README.md": """# Zral full-stack application

Generated as a React/Vite web app and Node.js HTTP API starter.
Install dependencies with `npm install`. Run the web app with `npm run dev`,
or build and start the API with `npm run start:api`. The generated code has
not been built, tested, or approved.
""",
}

_REACT_DEPENDENCIES = {
    "react": "18.3.1",
    "react-dom": "18.3.1",
}
_REACT_DEV_DEPENDENCIES = {
    "@types/react": "18.3.18",
    "@types/react-dom": "18.3.5",
    "@vitejs/plugin-react": "4.3.4",
    "typescript": "5.7.2",
    "vite": "6.0.5",
}
_API_DEV_DEPENDENCIES = {
    "@types/node": "22.10.2",
    "typescript": "5.7.2",
}


class TemplateRegistry:
    def __init__(self) -> None:
        self._templates = {
            "web-app": ProjectTemplate(
                name="web-app",
                description="React and Vite TypeScript web application.",
                files=_immutable(_WEB_FILES),
                dependencies=_immutable(_REACT_DEPENDENCIES),
                dev_dependencies=_immutable(_REACT_DEV_DEPENDENCIES),
                scripts=_immutable(
                    {
                        "dev": "vite",
                        "build": "tsc --noEmit && vite build",
                        "preview": "vite preview",
                    }
                ),
            ),
            "api-service": ProjectTemplate(
                name="api-service",
                description="Node.js TypeScript HTTP API using built-in modules.",
                files=_immutable(_API_FILES),
                dependencies=_immutable({}),
                dev_dependencies=_immutable(_API_DEV_DEPENDENCIES),
                scripts=_immutable(
                    {
                        "build": "tsc",
                        "start": "node dist/server.js",
                    }
                ),
            ),
            "fullstack": ProjectTemplate(
                name="fullstack",
                description="React/Vite web app with a Node.js HTTP API.",
                files=_immutable(_FULLSTACK_FILES),
                dependencies=_immutable(_REACT_DEPENDENCIES),
                dev_dependencies=_immutable(
                    {**_REACT_DEV_DEPENDENCIES, **_API_DEV_DEPENDENCIES}
                ),
                scripts=_immutable(
                    {
                        "dev": "vite",
                        "build": "tsc --noEmit && vite build && npm run build:api",
                        "build:api": "tsc -p tsconfig.api.json",
                        "start:api": "npm run build:api && node dist/api/server.js",
                        "preview": "vite preview",
                    }
                ),
            ),
        }

    def get(self, name: str) -> ProjectTemplate:
        try:
            return self._templates[name]
        except KeyError as error:
            available = ", ".join(sorted(self._templates))
            raise ValueError(
                f"Unknown project template '{name}'. Choose one of: {available}."
            ) from error

    def list_templates(self) -> tuple[ProjectTemplate, ...]:
        return tuple(self._templates[name] for name in sorted(self._templates))
