// Only the separately built durable FastAPI staging UI uses this capability set.
export const durableStage = import.meta.env.VITE_DURABLE_STAGE === 'true';
