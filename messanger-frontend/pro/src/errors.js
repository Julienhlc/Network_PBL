import { errorMessage } from "../../src/api/http";

// Friendlier wording than axios' bare "Network Error" when the API is
// unreachable (server down, offline, or blocked by CORS).
export function describeError(error) {
  if (error?.code === "ERR_NETWORK") {
    return "Can't reach the AirMes server. Check your connection and try again.";
  }
  return errorMessage(error);
}
