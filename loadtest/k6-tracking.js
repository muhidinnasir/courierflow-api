import http from "k6/http";
import { check, sleep } from "k6";

// Usage:
//   BASE_URL=http://127.0.0.1:8000 TRACKING_NUMBER=CF-261229-ABCDEF01 k6 run loadtest/k6-tracking.js
export const options = {
  stages: [
    { duration: "15s", target: 20 },
    { duration: "30s", target: 50 },
    { duration: "15s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<150"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
const TRACKING_NUMBER = __ENV.TRACKING_NUMBER || "CF-261229-DEMO0001";

export default function () {
  const res = http.get(`${BASE_URL}/api/v1/tracking/${TRACKING_NUMBER}`);
  check(res, {
    "status is 200 or 404": (r) => r.status === 200 || r.status === 404,
    "has request id header": (r) => Boolean(r.headers["X-Request-Id"]),
  });
  sleep(0.2);
}
