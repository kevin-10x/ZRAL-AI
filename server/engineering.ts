export type ServiceItem = {
  code: string;
  slug: string;
  title: string;
  description: string;
  cta: string;
  deliverables: string[];
};

export const SERVICES_CATALOG: ServiceItem[] = [
  {
    code: '01',
    slug: 'web-development',
    title: 'Web Development',
    description:
      'Building fast, modern, responsive, and search-optimized web applications tailored to your business goals.',
    cta: 'Start an inquiry',
    deliverables: ['Responsive UI & Design Systems', 'Core Web Vitals & SEO', 'Full-Stack Web Apps'],
  },
  {
    code: '02',
    slug: 'system-development',
    title: 'System Development',
    description:
      'Designing scalable, efficient, and robust backend systems and custom software architectures.',
    cta: 'Start an inquiry',
    deliverables: ['API & Microservice Design', 'Database Architecture', 'Cloud-Native Infrastructure'],
  },
  {
    code: '03',
    slug: 'ai-development',
    title: 'AI Development',
    description:
      'Integrating intelligent solutions, machine learning datasets, and LLM architectures into digital products.',
    cta: 'Start an inquiry',
    deliverables: ['LLM Workflows & Agents', 'RAG & Evaluation Pipelines', 'AI Product Integration'],
  },
  {
    code: '04',
    slug: 'data-science',
    title: 'Data Science',
    description:
      'Preparing datasets, building machine learning models, and turning complex data into predictive power.',
    cta: 'Start an inquiry',
    deliverables: ['Feature Engineering', 'Predictive Modeling', 'Experiment Tracking'],
  },
  {
    code: '05',
    slug: 'data-analysis',
    title: 'Data Analysis',
    description:
      'Synthesizing raw operational data into clear, interactive dashboards and strategic insights.',
    cta: 'Start an inquiry',
    deliverables: ['Executive KPI Dashboards', 'Data Pipelines & Cleansing', 'Decision Analytics'],
  },
  {
    code: '06',
    slug: 'cybersecurity',
    title: 'Cybersecurity',
    description:
      'Securing codebases, protecting user authentication portals, and preventing web system vulnerabilities.',
    cta: 'Start an inquiry',
    deliverables: ['Code & Auth Audits', 'Threat Modeling', 'Hardening & Monitoring'],
  },
];

// ---------- 1. Formal Methods (BFS State-Space Model Checker) ----------

export type StateTransition = {
  from: string;
  event: string;
  to: string;
  guard?: string | null;
};

export type StateMachineSpec = {
  states: string[];
  initial_state: string;
  terminal_states: string[];
  forbidden_states: string[];
  transitions: StateTransition[];
};

export type ModelCheckResult = {
  status: 'passed' | 'failed' | 'warning';
  reachable_states: string[];
  unreachable_states: string[];
  deadlock_states: string[];
  violations: { type: string; state: string; message: string; trace: string[] }[];
  warnings: string[];
  checked_at: string;
};

export function runBfsModelCheck(spec: StateMachineSpec): ModelCheckResult {
  const states = [...new Set(spec.states.map((s) => s.trim()).filter(Boolean))];
  const stateSet = new Set(states);
  const terminalSet = new Set(spec.terminal_states.map((s) => s.trim()).filter((s) => stateSet.has(s)));
  const forbiddenSet = new Set(spec.forbidden_states.map((s) => s.trim()).filter((s) => stateSet.has(s)));
  const violations: ModelCheckResult['violations'] = [];
  const warnings: string[] = [];

  if (!spec.initial_state || !stateSet.has(spec.initial_state)) {
    violations.push({
      type: 'invalid_initial_state',
      state: spec.initial_state || '(none)',
      message: 'Initial state must exist in the declared states list.',
      trace: [],
    });
    return {
      status: 'failed',
      reachable_states: [],
      unreachable_states: states,
      deadlock_states: [],
      violations,
      warnings,
      checked_at: new Date().toISOString(),
    };
  }

  const adj = new Map<string, StateTransition[]>();
  for (const state of states) adj.set(state, []);
  for (const t of spec.transitions) {
    if (!stateSet.has(t.from) || !stateSet.has(t.to)) {
      warnings.push(`Transition "${t.event}" references an undeclared state (${t.from} → ${t.to}).`);
      continue;
    }
    adj.get(t.from)!.push(t);
  }

  const visited = new Set<string>([spec.initial_state]);
  const parent = new Map<string, { prev: string; event: string }>();
  const queue: string[] = [spec.initial_state];

  while (queue.length > 0) {
    const current = queue.shift()!;
    for (const edge of adj.get(current) ?? []) {
      if (!visited.has(edge.to)) {
        visited.add(edge.to);
        parent.set(edge.to, { prev: current, event: edge.event });
        queue.push(edge.to);
      }
    }
  }

  const buildTrace = (target: string): string[] => {
    const steps: string[] = [target];
    let cursor = target;
    while (parent.has(cursor)) {
      const p = parent.get(cursor)!;
      steps.unshift(`${p.prev} --[${p.event}]-->`);
      cursor = p.prev;
    }
    return steps;
  };

  for (const bad of forbiddenSet) {
    if (visited.has(bad)) {
      violations.push({
        type: 'forbidden_state_reachable',
        state: bad,
        message: `Forbidden state "${bad}" is reachable from "${spec.initial_state}".`,
        trace: buildTrace(bad),
      });
    }
  }

  const deadlock_states: string[] = [];
  for (const st of visited) {
    const outgoing = adj.get(st) ?? [];
    if (outgoing.length === 0 && !terminalSet.has(st)) {
      deadlock_states.push(st);
      violations.push({
        type: 'deadlock',
        state: st,
        message: `State "${st}" has no outgoing transitions and is not marked terminal.`,
        trace: buildTrace(st),
      });
    }
  }

  const unreachable_states = states.filter((s) => !visited.has(s));
  if (unreachable_states.length > 0) {
    warnings.push(`${unreachable_states.length} declared state(s) cannot be reached from "${spec.initial_state}".`);
  }
  if (terminalSet.size === 0) {
    warnings.push('No terminal states declared; verify whether this machine runs continuously.');
  }

  return {
    status: violations.length > 0 ? 'failed' : warnings.length > 0 ? 'warning' : 'passed',
    reachable_states: [...visited],
    unreachable_states,
    deadlock_states,
    violations,
    warnings,
    checked_at: new Date().toISOString(),
  };
}

// ---------- 2. Database Architect (Validator, SQL DDL & Mermaid ERD) ----------

export type DbColumn = {
  name: string;
  data_type: string;
  primary_key: boolean;
  nullable: boolean;
  unique: boolean;
  default_value?: string | null;
  references?: string | null; // e.g. "users.id"
};

export type DbTable = {
  name: string;
  description?: string | null;
  columns: DbColumn[];
};

export type DbValidationResult = {
  status: 'valid' | 'warning' | 'invalid';
  errors: string[];
  warnings: string[];
  sql_ddl: string;
  mermaid_erd: string;
};

function safeIdent(input: string): string {
  return input.trim().toLowerCase().replace(/[^a-z0-9_]/g, '_') || 'item';
}

function safeSqlType(input: string): string {
  const cleaned = input.trim().replace(/[^a-zA-Z0-9_(), ]/g, '');
  return cleaned || 'TEXT';
}

export function analyzeDatabaseTables(tables: DbTable[]): DbValidationResult {
  const errors: string[] = [];
  const warnings: string[] = [];
  const tableNames = new Set<string>();
  const columnMap = new Map<string, Set<string>>();

  for (const table of tables) {
    const tName = safeIdent(table.name);
    if (tableNames.has(tName)) errors.push(`Duplicate table name "${tName}".`);
    tableNames.add(tName);
    const cols = new Set<string>();
    let hasPk = false;
    for (const col of table.columns) {
      const cName = safeIdent(col.name);
      if (cols.has(cName)) errors.push(`Duplicate column "${cName}" in table "${tName}".`);
      cols.add(cName);
      if (col.primary_key) hasPk = true;
    }
    columnMap.set(tName, cols);
    if (!hasPk) warnings.push(`Table "${tName}" does not define a primary key.`);
    if (table.columns.length === 0) errors.push(`Table "${tName}" has no columns.`);
  }

  const sqlLines: string[] = ['-- Generated by Zral AI Database Architect'];
  const erdLines: string[] = ['erDiagram'];
  const erdRels: string[] = [];

  for (const table of tables) {
    const tName = safeIdent(table.name);
    const colDefs: string[] = [];
    erdLines.push(`  ${tName} {`);
    for (const col of table.columns) {
      const cName = safeIdent(col.name);
      const sqlType = safeSqlType(col.data_type);
      const parts = [`  ${cName} ${sqlType}`];
      if (col.primary_key) parts.push('PRIMARY KEY');
      if (!col.nullable && !col.primary_key) parts.push('NOT NULL');
      if (col.unique && !col.primary_key) parts.push('UNIQUE');
      if (col.default_value && col.default_value.trim()) {
        const safeDefault = col.default_value.trim().replace(/;/g, '');
        parts.push(`DEFAULT ${safeDefault}`);
      }
      if (col.references && col.references.includes('.')) {
        const [refTableRaw, refColRaw] = col.references.split('.');
        const refTable = safeIdent(refTableRaw);
        const refCol = safeIdent(refColRaw);
        if (!tableNames.has(refTable) || !columnMap.get(refTable)?.has(refCol)) {
          errors.push(`Foreign key ${tName}.${cName} references missing ${refTable}.${refCol}.`);
        } else {
          parts.push(`REFERENCES ${refTable}(${refCol})`);
          erdRels.push(`  ${refTable} ||--o{ ${tName} : "${cName}"`);
        }
      }
      colDefs.push(parts.join(' '));
      const keyTag = col.primary_key ? ' PK' : col.references ? ' FK' : col.unique ? ' UK' : '';
      erdLines.push(`    ${sqlType.replace(/\s+/g, '_').replace(/[(),]/g, '')} ${cName}${keyTag}`);
    }
    erdLines.push('  }');
    sqlLines.push(`CREATE TABLE IF NOT EXISTS ${tName} (\n${colDefs.join(',\n')}\n);`);
    sqlLines.push('');
  }

  for (const rel of erdRels) erdLines.push(rel);

  return {
    status: errors.length > 0 ? 'invalid' : warnings.length > 0 ? 'warning' : 'valid',
    errors,
    warnings,
    sql_ddl: sqlLines.join('\n').trim(),
    mermaid_erd: erdLines.join('\n'),
  };
}

// ---------- 3. API Design (Validator & OpenAPI 3.1 Generator) ----------

export type ApiEndpoint = {
  id: string;
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  path: string;
  summary: string;
  tag: string;
  auth_required: boolean;
  request_body_hint?: string | null;
  response_codes: number[];
  linked_requirement_codes: string[];
};

export type ApiDesignAnalysis = {
  status: 'valid' | 'warning' | 'invalid';
  errors: string[];
  warnings: string[];
  openapi: Record<string, unknown>;
};

export function analyzeApiEndpoints(
  projectName: string,
  endpoints: ApiEndpoint[],
): ApiDesignAnalysis {
  const errors: string[] = [];
  const warnings: string[] = [];
  const seen = new Set<string>();
  const paths: Record<string, Record<string, unknown>> = {};

  for (const ep of endpoints) {
    const cleanPath = ep.path.startsWith('/') ? ep.path.trim() : `/${ep.path.trim()}`;
    const key = `${ep.method} ${cleanPath}`;
    if (seen.has(key)) errors.push(`Duplicate endpoint ${key}.`);
    seen.add(key);

    if (ep.method !== 'GET' && !ep.auth_required && !/\/(login|register|health|inquiries|services)/.test(cleanPath)) {
      warnings.push(`${key} modifies data without authentication required.`);
    }
    if (!ep.response_codes.some((code) => code >= 200 && code < 300)) {
      warnings.push(`${key} should document at least one 2xx success response.`);
    }

    const pathParams = [...cleanPath.matchAll(/\{([a-zA-Z0-9_]+)\}/g)].map((m) => ({
      name: m[1],
      in: 'path',
      required: true,
      schema: { type: 'string' },
    }));

    const responses: Record<string, unknown> = {};
    for (const code of ep.response_codes) {
      responses[String(code)] = {
        description:
          code === 200
            ? 'Success'
            : code === 201
              ? 'Created'
              : code === 204
                ? 'No content'
                : code === 400
                  ? 'Bad request'
                  : code === 401
                    ? 'Unauthorized'
                    : code === 403
                      ? 'Forbidden'
                      : code === 404
                        ? 'Not found'
                        : code === 409
                          ? 'Conflict'
                          : code === 422
                            ? 'Validation error'
                            : 'Response',
      };
    }

    const op: Record<string, unknown> = {
      summary: ep.summary,
      tags: [ep.tag || 'General'],
      parameters: pathParams,
      responses,
    };
    if (ep.auth_required) op.security = [{ bearerAuth: [] }];
    if (['POST', 'PUT', 'PATCH'].includes(ep.method)) {
      op.requestBody = {
        required: true,
        content: {
          'application/json': {
            schema: { type: 'object', description: ep.request_body_hint || 'Request payload' },
          },
        },
      };
    }
    paths[cleanPath] = paths[cleanPath] || {};
    paths[cleanPath][ep.method.toLowerCase()] = op;
  }

  return {
    status: errors.length > 0 ? 'invalid' : warnings.length > 0 ? 'warning' : 'valid',
    errors,
    warnings,
    openapi: {
      openapi: '3.1.0',
      info: {
        title: `${projectName} API`,
        version: '1.0.0',
        description: 'Generated by Zral AI API Design Studio',
      },
      components: {
        securitySchemes: {
          bearerAuth: { type: 'http', scheme: 'bearer', bearerFormat: 'JWT' },
        },
      },
      paths,
    },
  };
}

// ---------- 4. Testing Studio Coverage ----------

export type TestCaseItem = {
  id: string;
  code: string;
  title: string;
  level: 'unit' | 'integration' | 'e2e' | 'performance';
  priority: 'critical' | 'high' | 'medium' | 'low';
  preconditions: string;
  steps: string[];
  expected_result: string;
  status: 'draft' | 'passed' | 'failed' | 'blocked';
  linked_requirement_codes: string[];
};

export function computeTestCoverage(
  requirements: { requirement_code: string; status: string }[],
  cases: TestCaseItem[],
) {
  const total = cases.length;
  const passed = cases.filter((c) => c.status === 'passed').length;
  const failed = cases.filter((c) => c.status === 'failed').length;
  const blocked = cases.filter((c) => c.status === 'blocked').length;
  const draft = cases.filter((c) => c.status === 'draft').length;
  const coveredCodes = new Set<string>();
  for (const c of cases) {
    for (const code of c.linked_requirement_codes) coveredCodes.add(code);
  }
  const relevantReqs = requirements.filter((r) => r.status !== 'rejected');
  const coveredReqs = relevantReqs.filter((r) => coveredCodes.has(r.requirement_code)).length;
  const uncoveredCodes = relevantReqs
    .filter((r) => !coveredCodes.has(r.requirement_code))
    .map((r) => r.requirement_code);

  return {
    total_cases: total,
    passed,
    failed,
    blocked,
    draft,
    pass_rate: total > 0 ? Math.round((passed / total) * 100) : 0,
    total_requirements: relevantReqs.length,
    covered_requirements: coveredReqs,
    requirement_coverage_pct:
      relevantReqs.length > 0 ? Math.round((coveredReqs / relevantReqs.length) * 100) : 0,
    uncovered_requirement_codes: uncoveredCodes,
  };
}

// ---------- 5. Security Analysis Automated Scanner ----------

export type SecurityFindingInput = {
  title: string;
  category: 'authentication' | 'authorization' | 'data_protection' | 'input_validation' | 'transport' | 'operations';
  severity: 'critical' | 'high' | 'medium' | 'low';
  recommendation: string;
  evidence: string;
  source: 'automated' | 'manual';
};

export function runSecurityScan(context: {
  requirements: { requirement_code: string; title: string; description: string; requirement_type: string }[];
  dbTables: DbTable[];
  apiEndpoints: ApiEndpoint[];
}): SecurityFindingInput[] {
  const findings: SecurityFindingInput[] = [];
  const allReqText = context.requirements
    .map((r) => `${r.title} ${r.description}`.toLowerCase())
    .join(' ');

  if (context.requirements.length > 0 && !/auth|login|sign[- ]?in|sso|oauth|jwt|session/.test(allReqText)) {
    findings.push({
      title: 'Missing explicit authentication requirement',
      category: 'authentication',
      severity: 'high',
      recommendation: 'Define authentication flows, password rules, and session expiration before implementation.',
      evidence: `Reviewed ${context.requirements.length} requirement(s); none specify authentication controls.`,
      source: 'automated',
    });
  }

  if (context.requirements.length > 0 && !/rate[- ]?limit|throttl|audit|log/.test(allReqText)) {
    findings.push({
      title: 'No rate-limiting or audit logging requirement',
      category: 'operations',
      severity: 'medium',
      recommendation: 'Add rate limits on authentication/write routes and audit logs for sensitive changes.',
      evidence: 'Requirements do not mention throttling or audit trails.',
      source: 'automated',
    });
  }

  for (const ep of context.apiEndpoints) {
    const cleanPath = ep.path.startsWith('/') ? ep.path : `/${ep.path}`;
    if (
      ['POST', 'PUT', 'PATCH', 'DELETE'].includes(ep.method) &&
      !ep.auth_required &&
      !/\/(login|register|health|inquiries|services)/.test(cleanPath)
    ) {
      findings.push({
        title: `Unauthenticated write endpoint: ${ep.method} ${cleanPath}`,
        category: 'authorization',
        severity: 'critical',
        recommendation: 'Require bearer authentication and workspace/resource role checks on mutating endpoints.',
        evidence: `${ep.method} ${cleanPath} is marked auth_required = false.`,
        source: 'automated',
      });
    }
  }

  for (const table of context.dbTables) {
    for (const col of table.columns) {
      const colLower = col.name.toLowerCase();
      if (/^password$|secret|api_key|private_key/.test(colLower)) {
        findings.push({
          title: `Sensitive column naming in ${table.name}.${col.name}`,
          category: 'data_protection',
          severity: 'high',
          recommendation: 'Store password hashes (bcrypt/argon2) or encrypted secret references rather than plaintext values.',
          evidence: `Column "${col.name}" found in table "${table.name}".`,
          source: 'automated',
        });
      }
      if (/email|phone|ssn|token/.test(colLower) && !col.unique && colLower === 'email') {
        findings.push({
          title: `Consider unique constraint on ${table.name}.${col.name}`,
          category: 'input_validation',
          severity: 'low',
          recommendation: 'Enforce uniqueness and normalization on account identifier columns to prevent duplicates.',
          evidence: `Column "${table.name}.${col.name}" is not marked UNIQUE.`,
          source: 'automated',
        });
      }
    }
  }

  if (findings.length === 0) {
    findings.push({
      title: 'Baseline automated checks passed',
      category: 'operations',
      severity: 'low',
      recommendation: 'Add API endpoints, database tables, and requirements to expand automated coverage.',
      evidence: 'No critical or high static issues detected across current artifacts.',
      source: 'automated',
    });
  }

  return findings;
}
