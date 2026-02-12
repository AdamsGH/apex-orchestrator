import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import * as backend from './backend/index.js';
import * as frontend from './frontend/index.js';
import * as operations from './operations/index.js';

export function registerAllTools(server: Server): void {
  // Backend tools (9)
  backend.apiEndpoint.register(server);
  backend.botHandler.register(server);
  backend.config.register(server);
  backend.dbModel.register(server);
  backend.dbEnum.register(server);
  backend.docker.register(server);
  backend.migration.register(server);
  backend.pydantic.register(server);
  backend.repository.register(server);

  // Frontend tools (5)
  frontend.apiClient.register(server);
  frontend.reactComponent.register(server);
  frontend.route.register(server);
  frontend.translation.register(server);
  frontend.tsType.register(server);

  // Operations tools (2)
  operations.justfile.register(server);
}
