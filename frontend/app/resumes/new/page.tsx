"use client";

import { useState, useRef, type FormEvent, type DragEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Plus, Trash2, X, Upload, FileText, Loader2, CheckCircle2 } from "lucide-react";
import { api, apiClient } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";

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
   Page Component
   ================================================================ */

export default function CreateResumePage() {
  const router = useRouter();

  // --- Section A: Basic Info ---

  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");

  // --- Section B: Education ---

  const [educations, setEducations] = useState<EducationItem[]>([]);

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

  // --- Section C: Internships ---

  const [internships, setInternships] = useState<InternshipItem[]>([]);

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

  // --- Section D: Projects ---

  const [projects, setProjects] = useState<ProjectItem[]>([]);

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

  // --- Section E: Skills ---

  const [skills, setSkills] = useState<string[]>([]);
  const [skillInput, setSkillInput] = useState("");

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

  // --- Section F: Awards ---

  const [awards, setAwards] = useState<AwardItem[]>([]);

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

  // --- PDF Upload ---

  const [pdfUploading, setPdfUploading] = useState(false);
  const [pdfUploaded, setPdfUploaded] = useState(false);
  const [pdfError, setPdfError] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  function handleDragOver(e: DragEvent) {
    e.preventDefault();
    setDragOver(true);
  }

  function handleDragLeave() {
    setDragOver(false);
  }

  function handleDrop(e: DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) uploadPdf(file);
  }

  async function uploadPdf(file: File) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setPdfError("Only PDF files are supported");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setPdfError("File size exceeds 10 MB limit");
      return;
    }

    setPdfUploading(true);
    setPdfError("");
    setPdfUploaded(false);

    try {
      const formData = new FormData();
      formData.append("file", file);

      const res = await apiClient.post("/resumes/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });

      const parsed = res.data?.data?.parsed;
      if (!parsed) throw new Error("No parsed data returned");

      // Auto-populate form fields
      if (parsed.name) setName(parsed.name);
      if (parsed.phone) setPhone(parsed.phone);
      if (parsed.email) setEmail(parsed.email);

      if (parsed.education?.length) {
        setEducations(
          parsed.education.map((edu: Record<string, string>) => ({
            id: nextId(),
            school: edu.school || "",
            degree: edu.degree || "",
            major: edu.major || "",
            startDate: edu.start_date || "",
            endDate: edu.end_date || "",
            gpa: edu.gpa || "",
          }))
        );
      }

      if (parsed.internships?.length) {
        setInternships(
          parsed.internships.map((i: Record<string, string>) => ({
            id: nextId(),
            company: i.company || "",
            position: i.position || "",
            startDate: i.start_date || "",
            endDate: i.end_date || "",
            description: i.description || "",
          }))
        );
      }

      if (parsed.projects?.length) {
        setProjects(
          parsed.projects.map((p: Record<string, unknown>) => ({
            id: nextId(),
            name: (p.name as string) || "",
            role: (p.role as string) || "",
            description: (p.description as string) || "",
            technologies: Array.isArray(p.tech_stack) ? p.tech_stack.join(", ") : "",
          }))
        );
      }

      if (parsed.skills?.length) setSkills(parsed.skills);

      if (parsed.awards?.length) {
        setAwards(
          parsed.awards.map((a: Record<string, string>) => ({
            id: nextId(),
            name: a.name || "",
            date: a.date || "",
            description: a.description || "",
          }))
        );
      }

      setPdfUploaded(true);
    } catch (err: unknown) {
      const msg =
        err && typeof err === "object" && "message" in err
          ? (err as { message: string }).message
          : "PDF parsing failed, please fill in manually";
      setPdfError(msg);
    } finally {
      setPdfUploading(false);
    }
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

  // --- Submit ---

  async function handleSubmit(isCurrent: boolean) {
    if (!validate()) return;

    setSubmitting(true);
    setSubmitError("");

    const payload = {
      name: name.trim(),
      phone: phone.trim(),
      email: email.trim(),
      is_current: isCurrent,
      education: educations.map(({ id, startDate, endDate, ...rest }) => ({
        ...rest,
        start_date: startDate,
        end_date: endDate,
      })),
      internships: internships.map(({ id, startDate, endDate, ...rest }) => ({
        ...rest,
        start_date: startDate,
        end_date: endDate,
      })),
      projects: projects.map(({ id, ...rest }) => ({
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
      await api.post("/resumes", payload);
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
        <h1 className="text-2xl font-bold text-[var(--color-text-primary)]">{"创建简历"}</h1>
      </div>

      {/* Submit Error Alert */}
      {submitError && (
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950 dark:text-red-400">
          {submitError}
        </div>
      )}

      <div className="space-y-6">
        {/* PDF Upload Card */}
        <Card className={cn(
          "border-2 transition-colors",
          dragOver ? "border-blue-400 bg-blue-50 dark:bg-blue-950" : "border-dashed border-[var(--color-border)]",
          pdfUploaded && "border-green-400"
        )}>
          <CardContent className="p-6">
            <div
              className="flex flex-col items-center gap-3 text-center"
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
            >
              {pdfUploading ? (
                <>
                  <Loader2 className="h-10 w-10 text-blue-500 animate-spin" />
                  <div>
                    <p className="font-medium text-[var(--color-text-primary)]">{"Parsing PDF..."}</p>
                    <p className="text-sm text-[var(--color-text-secondary)]">{"Extracting text and analyzing with AI..."}</p>
                  </div>
                </>
              ) : pdfUploaded ? (
                <>
                  <CheckCircle2 className="h-10 w-10 text-green-500" />
                  <div>
                    <p className="font-medium text-green-600 dark:text-green-400">{"PDF Parsed!"}</p>
                    <p className="text-sm text-[var(--color-text-secondary)]">
                      {"Fields have been auto-filled below. Please review and adjust before saving."}
                    </p>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setPdfUploaded(false);
                      setPdfError("");
                      if (fileInputRef.current) fileInputRef.current.value = "";
                    }}
                  >
                    {"Upload Another PDF"}
                  </Button>
                </>
              ) : (
                <>
                  <Upload className="h-10 w-10 text-[var(--color-text-secondary)]" />
                  <div>
                    <p className="font-medium text-[var(--color-text-primary)]">
                      {"Quick Import: Upload PDF Resume"}
                    </p>
                    <p className="text-sm text-[var(--color-text-secondary)]">
                      {"Drag & drop your PDF resume, or click to select. AI will auto-fill all fields."}
                    </p>
                  </div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf"
                    title="Upload PDF Resume"
                    className="hidden"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) uploadPdf(file);
                    }}
                  />
                  <Button
                    variant="outline"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    <FileText className="h-4 w-4 mr-2" />
                    {"Select PDF File"}
                  </Button>
                </>
              )}
              {pdfError && (
                <p className="text-sm text-red-500 mt-1">{pdfError}</p>
              )}
            </div>
          </CardContent>
        </Card>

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
        <div className="max-w-3xl mx-auto px-4 py-4 flex flex-col sm:flex-row items-center gap-3">
          <Button
            variant="gradient"
            size="lg"
            className="w-full sm:w-auto"
            disabled={submitting}
            onClick={() => handleSubmit(false)}
          >
            {submitting ? "保存中..." : "保存"}
          </Button>
          <Button
            variant="secondary"
            size="lg"
            className="w-full sm:w-auto"
            disabled={submitting}
            onClick={() => handleSubmit(true)}
          >
            {"保存并设为当前简历"}
          </Button>
        </div>
      </div>
    </div>
  );
}
