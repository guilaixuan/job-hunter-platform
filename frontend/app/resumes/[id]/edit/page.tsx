"use client";

import { useState, useEffect, useRef, useCallback, type FormEvent } from "react";
import { useRouter, useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Plus, Trash2, X, Sparkles, Loader2 } from "lucide-react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";

/* ================================================================
   Types
   ================================================================ */

interface EducationItem {
  id: string;
  school: string;
  degree: string;
  major: string;
  startDate: string;
  endDate: string;
  gpa: string;
}

interface InternshipItem {
  id: string;
  company: string;
  position: string;
  startDate: string;
  endDate: string;
  description: string;
}

interface ProjectItem {
  id: string;
  name: string;
  role: string;
  description: string;
  technologies: string;
}

interface AwardItem {
  id: string;
  name: string;
  date: string;
  description: string;
}

interface ResumeData {
  id: string;
  name: string;
  phone: string;
  email: string;
  is_current: boolean;
  education: Omit<EducationItem, "id">[];
  internships: Omit<InternshipItem, "id">[];
  projects: Omit<ProjectItem, "id">[];
  skills: string[];
  awards: Omit<AwardItem, "id">[];
}

interface JobContext {
  job_title: string;
  company: string;
  responsibilities: string;
  requirements: string;
}

interface FormErrors {
  name?: string;
  phone?: string;
  email?: string;
}

/* ================================================================
   Helpers
   ================================================================ */

let _idCounter = 0;
function nextId(): string {
  _idCounter += 1;
  return "item-" + Date.now() + "-" + _idCounter;
}

/* ================================================================
   Skeleton Form
   ================================================================ */

function FormSkeleton() {
  return (
    <div className="max-w-3xl mx-auto px-4 py-8 space-y-6">
      <div className="mb-8 space-y-3">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="h-8 w-40" />
      </div>
      {[1, 2, 3].map((i) => (
        <Card key={i}>
          <CardHeader>
            <Skeleton className="h-6 w-32" />
          </CardHeader>
          <CardContent className="space-y-4">
            <Skeleton className="h-10 w-full" />
            <div className="grid grid-cols-2 gap-4">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

/* ================================================================
   Page Component
   ================================================================ */

export default function EditResumePage() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const queryClient = useQueryClient();

  // --- Fetch existing resume ---
  const {
    data: resume,
    isLoading,
    isError,
    error,
  } = useQuery<ResumeData>({
    queryKey: ["resume", id],
    queryFn: () => api.get<ResumeData>("/resumes/" + id),
    enabled: !!id,
  });

  // --- Section A: Basic Info ---
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");

  // --- Dynamic list sections ---
  const [educations, setEducations] = useState<EducationItem[]>([]);
  const [internships, setInternships] = useState<InternshipItem[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [skills, setSkills] = useState<string[]>([]);
  const [skillInput, setSkillInput] = useState("");
  const [awards, setAwards] = useState<AwardItem[]>([]);

  // --- Pre-fill form when data loads ---
  useEffect(() => {
    if (!resume) return;
    setName(resume.name || "");
    setPhone(resume.phone || "");
    setEmail(resume.email || "");
    setEducations(
      (resume.education || []).map((e) => ({ ...e, id: nextId(), startDate: (e as Record<string, string>).start_date || "", endDate: (e as Record<string, string>).end_date || "" }))
    );
    setInternships(
      (resume.internships || []).map((i) => ({ ...i, id: nextId(), startDate: (i as Record<string, string>).start_date || "", endDate: (i as Record<string, string>).end_date || "" }))
    );
    setProjects(
      (resume.projects || []).map((p) => ({
        ...p,
        id: nextId(),
        technologies: (p as ProjectItem).technologies || "",
      }))
    );
    setSkills(resume.skills || []);
    setAwards(
      (resume.awards || []).map((a) => ({ ...a, id: nextId() }))
    );
  }, [resume]);

  // --- Dynamic list handlers ---

  function addEducation() {
    setEducations((prev) => [
      ...prev,
      { id: nextId(), school: "", degree: "", major: "", startDate: "", endDate: "", gpa: "" },
    ]);
  }
  function updateEducation(id: string, field: keyof EducationItem, value: string) {
    setEducations((prev) => prev.map((e) => (e.id === id ? { ...e, [field]: value } : e)));
  }
  function removeEducation(id: string) {
    setEducations((prev) => prev.filter((e) => e.id !== id));
  }

  function addInternship() {
    setInternships((prev) => [
      ...prev,
      { id: nextId(), company: "", position: "", startDate: "", endDate: "", description: "" },
    ]);
  }
  function updateInternship(id: string, field: keyof InternshipItem, value: string) {
    setInternships((prev) => prev.map((i) => (i.id === id ? { ...i, [field]: value } : i)));
  }
  function removeInternship(id: string) {
    setInternships((prev) => prev.filter((i) => i.id !== id));
  }

  function addProject() {
    setProjects((prev) => [
      ...prev,
      { id: nextId(), name: "", role: "", description: "", technologies: "" },
    ]);
  }
  function updateProject(id: string, field: keyof ProjectItem, value: string) {
    setProjects((prev) => prev.map((p) => (p.id === id ? { ...p, [field]: value } : p)));
  }
  function removeProject(id: string) {
    setProjects((prev) => prev.filter((p) => p.id !== id));
  }

  function addSkill() {
    const trimmed = skillInput.trim();
    if (trimmed && !skills.includes(trimmed)) {
      setSkills((prev) => [...prev, trimmed]);
      setSkillInput("");
    }
  }
  function handleSkillKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter") {
      e.preventDefault();
      addSkill();
    }
  }
  function removeSkill(index: number) {
    setSkills((prev) => prev.filter((_, i) => i !== index));
  }

  function addAward() {
    setAwards((prev) => [
      ...prev,
      { id: nextId(), name: "", date: "", description: "" },
    ]);
  }
  function updateAward(id: string, field: keyof AwardItem, value: string) {
    setAwards((prev) => prev.map((a) => (a.id === id ? { ...a, [field]: value } : a)));
  }
  function removeAward(id: string) {
    setAwards((prev) => prev.filter((a) => a.id !== id));
  }

  // --- Validation ---

  function validate(): boolean {
    const errs: FormErrors = {};
    if (!name.trim()) errs.name = "请输入简历名称";
    if (!phone.trim()) errs.phone = "请输入手机号";
    else if (!/^1[3-9]\d{9}$/.test(phone.trim())) errs.phone = "请输入有效的手机号";
    if (!email.trim()) errs.email = "请输入邮箱";
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) errs.email = "请输入有效的邮箱地址";
    setErrors(errs);
    return Object.keys(errs).length === 0;
  }

  // --- Submit (PUT) ---

  async function handleSubmit(e?: FormEvent) {
    if (e) e.preventDefault();
    if (!validate()) return;

    setSubmitting(true);
    setSubmitError("");

    const payload = {
      name: name.trim(),
      phone: phone.trim(),
      email: email.trim(),
      education: educations.map(({ id: _id, startDate, endDate, ...rest }) => ({
        ...rest,
        start_date: startDate,
        end_date: endDate,
      })),
      internships: internships.map(({ id: _id, startDate, endDate, ...rest }) => ({
        ...rest,
        start_date: startDate,
        end_date: endDate,
      })),
      projects: projects.map(({ id: _id, ...rest }) => ({
        ...rest,
        technologies: rest.technologies
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      })),
      skills,
      awards: awards.map((a) => a.name),
    };

    try {
      await api.put("/resumes/" + id, payload);
      queryClient.invalidateQueries({ queryKey: ["resume", id] });
      queryClient.invalidateQueries({ queryKey: ["resumes"] });
      router.push("/resumes");
    } catch (err: unknown) {
      const msg =
        err && typeof err === "object" && "message" in err
          ? (err as { message: string }).message
          : "保存失败，请稍后重试";
      setSubmitError(msg);
    } finally {
      setSubmitting(false);
    }
  }

  // --- AI Optimization Dialog ---

  const [optimizeOpen, setOptimizeOpen] = useState(false);
  const [jobContext, setJobContext] = useState<JobContext>({
    job_title: "",
    company: "",
    responsibilities: "",
    requirements: "",
  });
  const [optimizeStreaming, setOptimizeStreaming] = useState(false);
  const [optimizeContent, setOptimizeContent] = useState("");
  const [optimizeError, setOptimizeError] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const streamEndRef = useRef<HTMLDivElement | null>(null);

  // Auto-scroll streaming content
  useEffect(() => {
    if (optimizeStreaming && streamEndRef.current) {
      streamEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [optimizeContent, optimizeStreaming]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (abortRef.current) {
        abortRef.current.abort();
      }
    };
  }, []);

  function startOptimize() {
    setOptimizeContent("");
    setOptimizeError("");
    setOptimizeStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    const baseUrl =
      process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";
    const url = baseUrl + "/resumes/" + id + "/optimize";

    fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + (localStorage.getItem("auth_token") || ""),
      },
      body: JSON.stringify({
        job_context: {
          job_title: jobContext.job_title || "",
          company: jobContext.company || "",
          responsibilities: jobContext.responsibilities || "",
          requirements: jobContext.requirements || "",
        },
      }),
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          const errText = await response.text().catch(() => "Unknown error");
          throw new Error(errText || "HTTP " + response.status);
        }

        const reader = response.body?.getReader();
        if (!reader) throw new Error("No response body");

        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            const payload = line.slice(6).trim();

            if (payload === "[DONE]") {
              setOptimizeStreaming(false);
              return;
            }

            try {
              const parsed = JSON.parse(payload);
              if (parsed.error) {
                setOptimizeError(parsed.error);
                setOptimizeStreaming(false);
                return;
              }
              if (parsed.content) {
                setOptimizeContent((prev) => prev + parsed.content);
              }
            } catch {
              // Non-JSON data line, treat as raw content
              if (payload && payload !== "[DONE]") {
                setOptimizeContent((prev) => prev + payload);
              }
            }
          }
        }
        setOptimizeStreaming(false);
      })
      .catch((err: Error) => {
        if (err.name === "AbortError") return;
        setOptimizeError(err.message || "优化请求失败");
        setOptimizeStreaming(false);
      });
  }

  function stopOptimize() {
    if (abortRef.current) {
      abortRef.current.abort();
    }
    setOptimizeStreaming(false);
  }

  async function applyOptimization() {
    try {
      await api.post("/resumes/" + id + "/save-optimized", {
        markdown: optimizeContent,
      });
      queryClient.invalidateQueries({ queryKey: ["resume", id] });
      setOptimizeOpen(false);
      // Refetch to show updated data
      queryClient.refetchQueries({ queryKey: ["resume", id] });
    } catch (err: unknown) {
      const msg =
        err && typeof err === "object" && "message" in err
          ? (err as { message: string }).message
          : "应用优化失败";
      setOptimizeError(msg);
    }
  }

  function closeOptimizeDialog() {
    stopOptimize();
    setOptimizeOpen(false);
    setOptimizeContent("");
    setOptimizeError("");
    setJobContext({ job_title: "", company: "", responsibilities: "", requirements: "" });
  }

  // --- Loading State ---

  if (isLoading) {
    return <FormSkeleton />;
  }

  // --- Error State ---

  if (isError) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16 text-center">
        <p className="text-lg text-red-500 mb-4">
          {"加载失败: " + (error instanceof Error ? error.message : "未知错误")}
        </p>
        <Button variant="outline" onClick={() => router.push("/resumes")}>
          {"返回简历列表"}
        </Button>
      </div>
    );
  }

  // --- Render ---

  return (
    <div className="max-w-3xl mx-auto px-4 py-8">
      {/* Header */}
      <div className="mb-8">
        <Link
          href="/resumes"
          className="inline-flex items-center gap-1.5 text-sm text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] transition-colors mb-4"
        >
          <ArrowLeft className="h-4 w-4" />
          {"返回简历列表"}
        </Link>
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold text-[var(--color-text-primary)]">
            {"编辑简历"}
          </h1>
          <Button variant="gradient" size="sm" onClick={() => setOptimizeOpen(true)}>
            <Sparkles className="h-4 w-4" />
            {"AI 优化此简历"}
          </Button>
        </div>
      </div>

      {/* Submit Error Alert */}
      {submitError && (
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950 dark:text-red-400">
          {submitError}
        </div>
      )}

      <div className="space-y-6">
        {/* Section A: Basic Info */}
        <Card>
          <CardHeader>
            <CardTitle>{"基本信息"}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <Label htmlFor="name">{"简历名称 *"}</Label>
              <Input
                id="name"
                placeholder={"例如：我的校招简历"}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
              {errors.name && (
                <p className="mt-1 text-xs text-red-500">{errors.name}</p>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <Label htmlFor="phone">{"手机号 *"}</Label>
                <Input
                  id="phone"
                  placeholder={"请输入手机号"}
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                />
                {errors.phone && (
                  <p className="mt-1 text-xs text-red-500">{errors.phone}</p>
                )}
              </div>
              <div>
                <Label htmlFor="email">{"邮箱 *"}</Label>
                <Input
                  id="email"
                  type="email"
                  placeholder={"请输入邮箱"}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
                {errors.email && (
                  <p className="mt-1 text-xs text-red-500">{errors.email}</p>
                )}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Section B: Education */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>{"教育经历"}</CardTitle>
            <Button variant="outline" size="sm" onClick={addEducation}>
              <Plus className="h-4 w-4" />
              {"添加教育经历"}
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            {educations.length === 0 && (
              <p className="text-sm text-[var(--color-text-muted)]">{"暂无教育经历，点击上方按钮添加"}</p>
            )}
            {educations.map((edu) => (
              <div
                key={edu.id}
                className="relative rounded-lg border border-[var(--color-border)] p-4 space-y-3"
              >
                <div className="absolute right-3 top-3">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-7 w-7 text-[var(--color-text-muted)] hover:text-red-500"
                    onClick={() => removeEducation(edu.id)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <Label>{"学校"}</Label>
                    <Input
                      placeholder={"学校名称"}
                      value={edu.school}
                      onChange={(e) => updateEducation(edu.id, "school", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label>{"学历"}</Label>
                    <Input
                      placeholder={"本科 / 硕士 / 博士"}
                      value={edu.degree}
                      onChange={(e) => updateEducation(edu.id, "degree", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label>{"专业"}</Label>
                    <Input
                      placeholder={"专业名称"}
                      value={edu.major}
                      onChange={(e) => updateEducation(edu.id, "major", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label>GPA</Label>
                    <Input
                      placeholder="3.8/4.0"
                      value={edu.gpa}
                      onChange={(e) => updateEducation(edu.id, "gpa", e.target.value)}
                    />
                  </div>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <Label>{"开始日期"}</Label>
                    <Input
                      type="date"
                      value={edu.startDate}
                      onChange={(e) => updateEducation(edu.id, "startDate", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label>{"结束日期"}</Label>
                    <Input
                      type="date"
                      value={edu.endDate}
                      onChange={(e) => updateEducation(edu.id, "endDate", e.target.value)}
                    />
                  </div>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        {/* Section C: Internships */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>{"实习经历"}</CardTitle>
            <Button variant="outline" size="sm" onClick={addInternship}>
              <Plus className="h-4 w-4" />
              {"添加实习经历"}
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            {internships.length === 0 && (
              <p className="text-sm text-[var(--color-text-muted)]">{"暂无实习经历，点击上方按钮添加"}</p>
            )}
            {internships.map((intern) => (
              <div
                key={intern.id}
                className="relative rounded-lg border border-[var(--color-border)] p-4 space-y-3"
              >
                <div className="absolute right-3 top-3">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-7 w-7 text-[var(--color-text-muted)] hover:text-red-500"
                    onClick={() => removeInternship(intern.id)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <Label>{"公司"}</Label>
                    <Input
                      placeholder={"公司名称"}
                      value={intern.company}
                      onChange={(e) => updateInternship(intern.id, "company", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label>{"职位"}</Label>
                    <Input
                      placeholder={"实习职位"}
                      value={intern.position}
                      onChange={(e) => updateInternship(intern.id, "position", e.target.value)}
                    />
                  </div>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <Label>{"开始日期"}</Label>
                    <Input
                      type="date"
                      value={intern.startDate}
                      onChange={(e) => updateInternship(intern.id, "startDate", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label>{"结束日期"}</Label>
                    <Input
                      type="date"
                      value={intern.endDate}
                      onChange={(e) => updateInternship(intern.id, "endDate", e.target.value)}
                    />
                  </div>
                </div>
                <div>
                  <Label>{"工作描述"}</Label>
                  <Textarea
                    placeholder={"描述你的实习工作内容与成果"}
                    rows={3}
                    value={intern.description}
                    onChange={(e) => updateInternship(intern.id, "description", e.target.value)}
                  />
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        {/* Section D: Projects */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>{"项目经历"}</CardTitle>
            <Button variant="outline" size="sm" onClick={addProject}>
              <Plus className="h-4 w-4" />
              {"添加项目经历"}
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            {projects.length === 0 && (
              <p className="text-sm text-[var(--color-text-muted)]">{"暂无项目经历，点击上方按钮添加"}</p>
            )}
            {projects.map((proj) => (
              <div
                key={proj.id}
                className="relative rounded-lg border border-[var(--color-border)] p-4 space-y-3"
              >
                <div className="absolute right-3 top-3">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-7 w-7 text-[var(--color-text-muted)] hover:text-red-500"
                    onClick={() => removeProject(proj.id)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <Label>{"项目名称"}</Label>
                    <Input
                      placeholder={"项目名称"}
                      value={proj.name}
                      onChange={(e) => updateProject(proj.id, "name", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label>{"担任角色"}</Label>
                    <Input
                      placeholder={"例如：前端开发"}
                      value={proj.role}
                      onChange={(e) => updateProject(proj.id, "role", e.target.value)}
                    />
                  </div>
                </div>
                <div>
                  <Label>{"项目描述"}</Label>
                  <Textarea
                    placeholder={"简要描述项目内容与成果"}
                    rows={2}
                    value={proj.description}
                    onChange={(e) => updateProject(proj.id, "description", e.target.value)}
                  />
                </div>
                <div>
                  <Label>{"技术栈（逗号分隔）"}</Label>
                  <Input
                    placeholder={"例如：React, TypeScript, Node.js"}
                    value={proj.technologies}
                    onChange={(e) => updateProject(proj.id, "technologies", e.target.value)}
                  />
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        {/* Section E: Skills */}
        <Card>
          <CardHeader>
            <CardTitle>{"技能标签"}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <Label>{"添加技能"}</Label>
              <Input
                placeholder={"输入技能名称后按 Enter 添加"}
                value={skillInput}
                onChange={(e) => setSkillInput(e.target.value)}
                onKeyDown={handleSkillKeyDown}
              />
            </div>
            {skills.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {skills.map((skill, idx) => (
                  <Badge key={idx} variant="secondary" className="gap-1 pr-1">
                    {skill}
                    <button
                      type="button"
                      onClick={() => removeSkill(idx)}
                      className="ml-0.5 inline-flex h-4 w-4 items-center justify-center rounded-full hover:bg-[var(--color-border)] transition-colors"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </Badge>
                ))}
              </div>
            )}
            {skills.length === 0 && (
              <p className="text-sm text-[var(--color-text-muted)]">{"暂无技能标签，在上方输入框中添加"}</p>
            )}
          </CardContent>
        </Card>

        {/* Section F: Awards */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>{"奖项证书"}</CardTitle>
            <Button variant="outline" size="sm" onClick={addAward}>
              <Plus className="h-4 w-4" />
              {"添加奖项"}
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            {awards.length === 0 && (
              <p className="text-sm text-[var(--color-text-muted)]">{"暂无奖项证书，点击上方按钮添加"}</p>
            )}
            {awards.map((award) => (
              <div
                key={award.id}
                className="relative rounded-lg border border-[var(--color-border)] p-4 space-y-3"
              >
                <div className="absolute right-3 top-3">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-7 w-7 text-[var(--color-text-muted)] hover:text-red-500"
                    onClick={() => removeAward(award.id)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <Label>{"奖项名称"}</Label>
                    <Input
                      placeholder={"奖项名称"}
                      value={award.name}
                      onChange={(e) => updateAward(award.id, "name", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label>{"获得日期"}</Label>
                    <Input
                      type="date"
                      value={award.date}
                      onChange={(e) => updateAward(award.id, "date", e.target.value)}
                    />
                  </div>
                </div>
                <div>
                  <Label>{"描述"}</Label>
                  <Textarea
                    placeholder={"简要描述奖项/证书"}
                    rows={2}
                    value={award.description}
                    onChange={(e) => updateAward(award.id, "description", e.target.value)}
                  />
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      {/* Spacer for sticky bottom bar */}
      <div className="h-24" />

      {/* Sticky Bottom Bar */}
      <div className="fixed bottom-0 left-0 right-0 z-40 border-t border-[var(--color-border)] bg-[var(--color-bg-secondary)]/95 backdrop-blur-md">
        <div className="max-w-3xl mx-auto px-4 py-4 flex items-center gap-3">
          <Button
            variant="gradient"
            size="lg"
            className="w-full sm:w-auto"
            disabled={submitting}
            onClick={() => handleSubmit()}
          >
            {submitting ? "保存中..." : "保存修改"}
          </Button>
        </div>
      </div>

      {/* ================================================================
          AI Optimization Dialog
          ================================================================ */}
      <Dialog open={optimizeOpen} onOpenChange={(open) => {
        if (!open) closeOptimizeDialog();
      }}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-[var(--color-accent)]" />
              {"AI 优化简历"}
            </DialogTitle>
            <DialogDescription>
              {"AI 将根据目标岗位要求，自动优化你的简历内容，提升匹配度。"}
            </DialogDescription>
          </DialogHeader>

          <div className="px-6 pb-6 space-y-4">
            {/* Job Context Fields */}
            {!optimizeStreaming && !optimizeContent && (
              <div className="space-y-3">
                <div>
                  <Label>{"目标岗位（选填）"}</Label>
                  <Input
                    placeholder={"例如：前端开发工程师"}
                    value={jobContext.job_title}
                    onChange={(e) =>
                      setJobContext((prev) => ({ ...prev, job_title: e.target.value }))
                    }
                  />
                </div>
                <div>
                  <Label>{"公司名称（选填）"}</Label>
                  <Input
                    placeholder={"例如：字节跳动"}
                    value={jobContext.company}
                    onChange={(e) =>
                      setJobContext((prev) => ({ ...prev, company: e.target.value }))
                    }
                  />
                </div>
                <div>
                  <Label>{"岗位要求（选填）"}</Label>
                  <Textarea
                    placeholder={"粘贴目标岗位的 JD 要求，AI 会针对性优化..."}
                    rows={4}
                    value={jobContext.requirements}
                    onChange={(e) =>
                      setJobContext((prev) => ({ ...prev, requirements: e.target.value }))
                    }
                  />
                </div>
              </div>
            )}

            {/* Streaming Content Area */}
            {(optimizeStreaming || optimizeContent) && (
              <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-tertiary)] p-4">
                <div className="max-h-96 overflow-y-auto">
                  {optimizeContent ? (
                    <pre className="text-sm text-[var(--color-text-primary)] whitespace-pre-wrap font-mono leading-relaxed">
                      {optimizeContent}
                      {optimizeStreaming && (
                        <span className="inline-block w-2 h-4 bg-[var(--color-accent)] animate-pulse ml-0.5 align-middle" />
                      )}
                    </pre>
                  ) : (
                    <div className="flex items-center justify-center py-12">
                      <Loader2 className="h-6 w-6 animate-spin text-[var(--color-accent)]" />
                      <span className="ml-3 text-sm text-[var(--color-text-secondary)]">
                        {"AI 正在优化中..."}
                      </span>
                    </div>
                  )}
                  <div ref={streamEndRef} />
                </div>
              </div>
            )}

            {/* Error */}
            {optimizeError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950 dark:text-red-400">
                {optimizeError}
              </div>
            )}

            {/* Action Buttons */}
            <div className="flex items-center justify-end gap-3 pt-2">
              {!optimizeStreaming && !optimizeContent && (
                <Button variant="gradient" onClick={startOptimize}>
                  <Sparkles className="h-4 w-4" />
                  {"开始优化"}
                </Button>
              )}

              {optimizeStreaming && (
                <Button variant="outline" onClick={stopOptimize}>
                  {"停止生成"}
                </Button>
              )}

              {optimizeContent && !optimizeStreaming && (
                <>
                  <Button variant="ghost" onClick={closeOptimizeDialog}>
                    {"关闭"}
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setOptimizeContent("");
                      startOptimize();
                    }}
                  >
                    {"重新优化"}
                  </Button>
                  <Button variant="gradient" onClick={applyOptimization}>
                    {"应用优化"}
                  </Button>
                </>
              )}

              {!optimizeContent && !optimizeStreaming && (
                <Button variant="ghost" onClick={closeOptimizeDialog}>
                  {"关闭"}
                </Button>
              )}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
