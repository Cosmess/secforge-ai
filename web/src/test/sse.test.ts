import { parseSse } from "../api/sse";

describe("parseSse", () => {
  it("extrai eventos completos e guarda o resto", () => {
    const chunk =
      'data: {"type":"state","assessment_id":"a","state":"running"}\n\n' +
      ": keepalive\n\n" +
      'data: {"type":"test.finished","assessment_id":"a","test_id":"T1","status":"PASS"}\n\n' +
      'data: {"type":"sta';
    const { events, rest } = parseSse(chunk);
    expect(events.map((e) => e.type)).toEqual(["state", "test.finished"]);
    expect(events[1]?.status).toBe("PASS");
    expect(rest).toBe('data: {"type":"sta');
  });

  it("ignora evento malformado", () => {
    expect(parseSse("data: {nope\n\n").events).toEqual([]);
  });
});
