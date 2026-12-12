import { afterEach, describe, expect, it, vi } from "vitest";
import { studentProgress, teacherProgress } from "@/lib/progress";

describe("progress API clients", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("requests only the current student's course endpoint with the access token and history paging", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ course_id: "course-1" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await studentProgress("access-token", "course/1", 30, 60);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/courses/course%2F1/progress/me?limit=30&offset=60", expect.objectContaining({
      headers: { Authorization: "Bearer access-token" },
    }));
  });

  it("requests owner-scoped teacher course analytics with roster paging", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ course_id: "course-1" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await teacherProgress("teacher-access-token", "course-1", 20, 40);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/courses/course-1/progress?limit=20&offset=40", expect.objectContaining({
      headers: { Authorization: "Bearer teacher-access-token" },
    }));
  });
});
