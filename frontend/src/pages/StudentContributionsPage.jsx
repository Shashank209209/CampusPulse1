import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  FileText,
  GraduationCap,
  Heart,
  LogIn,
  LogOut,
  Paperclip,
  Radio,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserCheck,
  XCircle,
} from "lucide-react";
import {
  approveContribution,
  claimContribution,
  getContributions,
  loginStudent,
  submitContribution,
} from "../api/endpoints";
import { resolveApiUrl } from "../api/client";
import KpiCard from "../components/common/KpiCard";
import LoadingSpinner from "../components/common/LoadingSpinner";
import ErrorBanner from "../components/common/ErrorBanner";
import Plot, { BASE_PLOT_CONFIG, BASE_PLOT_LAYOUT } from "../components/charts/PlotlyPlot";

const SESSION_KEY = "campuspulse_vtu_auth_usn";
const CHEER_STORAGE_KEY = "campuspulse_vtu_cheers";

const METHODS = [
  "Idle AC & Lights Shutoff",
  "Lab PC Batch Shutdown",
  "Daylight & Fan Optimization",
  "Post-Class Lights Sweep",
  "Post-Event Hall Shutdown",
  "Student Energy Audit / Drive",
];

const WRITING_PROMPTS = [
  {
    id: "ac-sweep",
    label: "Post-Class AC & Lights",
    roomId: "R001",
    method: "Idle AC & Lights Shutoff",
    kwh: "3.2",
    title: "Switched off idle classroom ACs & lights after afternoon session in R001",
    body:
      "After our afternoon lecture concluded at 16:00 IST in R001, 2 split ACs and 8 LED tubes were still running with no evening class scheduled. I coordinated with the floor attendant to turn off the cooling and lighting circuits cleanly, preventing ~3.2 kWh of idle waste.",
  },
  {
    id: "lab-pcs",
    label: "Lab PC Shutdown",
    roomId: "R012",
    method: "Lab PC Batch Shutdown",
    kwh: "4.8",
    title: "Powered down unattended lab monitors & HVAC after practical batch in R012",
    body:
      "Following our 16:30 laboratory session in R012, 22 monitors and both ACs remained active in standby/idle mode. Verified timetable was clear for the rest of the evening, powered down workstations cleanly with lab staff permission, and saved an estimated 4.8 kWh.",
  },
  {
    id: "daylight",
    label: "Daylight Harvesting",
    roomId: "R008",
    method: "Daylight & Fan Optimization",
    kwh: "2.1",
    title: "Used morning daylight & cross-ventilation in B02 R008 instead of AC",
    body:
      "Before our 09:30 AM class in R008 when Bengaluru outdoor temperature was 22°C, I opened window blinds and switched off 6 overhead lights and 1 AC unit, relying on natural light and ceiling fans for 3 continuous lecture hours.",
  },
  {
    id: "seminar",
    label: "Seminar Hall Wrap-Up",
    roomId: "R045",
    method: "Post-Event Hall Shutdown",
    kwh: "5.5",
    title: "Post-event projector, audio & cooling shutoff in Seminar Hall R045",
    body:
      "Immediately after our technical seminar ended at 13:30 in R045, ensured the projector, stage lights, and hall AC units were powered off rather than idling across the lunch hour, avoiding ~5.5 kWh of phantom load.",
  },
  {
    id: "awareness",
    label: "Peer Switch-Off Drive",
    roomId: "R022",
    method: "Student Energy Audit / Drive",
    kwh: "2.6",
    title: "Led 5-minute Switch-Off Before Exit briefing for classmates in R022",
    body:
      "Conducted a brief green-campus checklist session for 45 CSE peers in R022 showing how checking CampusPulse amber alerts and shutting off ACs/projectors before lunch saves campus electricity daily.",
  },
];

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      resolve(result.includes(",") ? result.split(",")[1] : result);
    };
    reader.onerror = () => reject(new Error(`Failed to read ${file.name}`));
    reader.readAsDataURL(file);
  });
}

function approvalBadge(claimStatus, aiStatus) {
  if (aiStatus !== "approved") {
    return { label: "Needs Revision", cls: "badge badge-high" };
  }
  if (claimStatus === "college_approved") {
    return { label: "College Approved", cls: "badge badge-ok" };
  }
  if (claimStatus === "claimed") {
    return { label: "Claimed · Pending Coordinator", cls: "badge badge-medium" };
  }
  return { label: "AI Approved · Claimable", cls: "badge badge-ok" };
}

function isImageAttachment(att) {
  return (att?.content_type || "").startsWith("image/");
}

export default function StudentContributionsPage({ onSourceChange }) {
  const [data, setData] = useState(null);
  const [rooms, setRooms] = useState([]);
  const [loggedUsn, setLoggedUsn] = useState(() => sessionStorage.getItem(SESSION_KEY) || "");
  const [loginInputUsn, setLoginInputUsn] = useState("1CR25CS105");
  const [loginPassword, setLoginPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loggingIn, setLoggingIn] = useState(false);
  const [loginHint, setLoginHint] = useState("");
  const [loginError, setLoginError] = useState(null);
  const passwordInputRef = React.useRef(null);

  const [activeTab, setActiveTab] = useState("workspace");
  const [autoRefreshLive, setAutoRefreshLive] = useState(false);

  const [activePromptId, setActivePromptId] = useState("");
  const [roomId, setRoomId] = useState("R001");
  const [methodCategory, setMethodCategory] = useState(METHODS[0]);
  const [title, setTitle] = useState("");
  const [blogText, setBlogText] = useState("");
  const [estimatedKwh, setEstimatedKwh] = useState("");
  const [attachments, setAttachments] = useState([]);

  const [searchQuery, setSearchQuery] = useState("");
  const [liveStatusFilter, setLiveStatusFilter] = useState("all");
  const [liveUsnFilter, setLiveUsnFilter] = useState("ALL");
  const [liveSort, setLiveSort] = useState("newest");
  const [expandedBlogId, setExpandedBlogId] = useState(null);
  const [cheers, setCheers] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(CHEER_STORAGE_KEY) || "{}");
    } catch {
      return {};
    }
  });

  const [lastReview, setLastReview] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [actionBusyId, setActionBusyId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [warning, setWarning] = useState(null);
  const [error, setError] = useState(null);

  const loadAll = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const contribRes = await getContributions();
      setData(contribRes.data);
      setRooms(contribRes.data?.rooms || []);
      setWarning(contribRes.warning);
      onSourceChange?.(contribRes.source);
    } catch (err) {
      setError(err.message || "Failed to load VTU student contributions.");
    } finally {
      if (!silent) setLoading(false);
    }
  }, [onSourceChange]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!autoRefreshLive || activeTab !== "live") return undefined;
    const id = setInterval(() => {
      loadAll(true);
    }, 10000);
    return () => clearInterval(id);
  }, [autoRefreshLive, activeTab, loadAll]);

  const students = data?.students || [];
  const allContributions = data?.contributions || [];
  const recommendedList = data?.college_recommendation_list || [];

  const activeStudent = useMemo(
    () => students.find((s) => s.usn === loggedUsn) || null,
    [students, loggedUsn]
  );

  useEffect(() => {
    if (loggedUsn && students.length && !students.some((s) => s.usn === loggedUsn)) {
      sessionStorage.removeItem(SESSION_KEY);
      setLoggedUsn("");
    }
  }, [loggedUsn, students]);

  const handleLogin = async (targetUsn, targetPassword = loginPassword, nextTab = "workspace") => {
    const clean = (targetUsn || "").trim().toUpperCase();
    if (!clean) {
      setLoginError("Please enter a valid VTU USN (e.g. 1CR25CS105).");
      return;
    }
    if (!targetPassword) {
      setLoginError("Please enter the CMRIT VTU portal password.");
      passwordInputRef.current?.focus();
      return;
    }
    setLoggingIn(true);
    setLoginError(null);
    setLoginHint("");
    try {
      const res = await loginStudent({ usn: clean, password: targetPassword });
      const verifiedUsn = res.data.student.usn;
      sessionStorage.setItem(SESSION_KEY, verifiedUsn);
      setLoggedUsn(verifiedUsn);
      setLoginPassword("");
      setActiveTab(nextTab);
      setLastReview(null);
    } catch (err) {
      setLoginError(err.message || "Invalid USN or VTU portal password.");
    } finally {
      setLoggingIn(false);
    }
  };

  const handleSwitchLoggedStudent = (nextUsn) => {
    const matched = students.find((s) => s.usn === nextUsn);
    if (!matched) return;
    sessionStorage.setItem(SESSION_KEY, matched.usn);
    setLoggedUsn(matched.usn);
    setLastReview(null);
  };

  const selectAccountForLogin = (usn, desiredTab = "workspace") => {
    setLoginInputUsn(usn);
    setLoginError(null);
    if (loginPassword) {
      handleLogin(usn, loginPassword, desiredTab);
      return;
    }
    setLoginHint(`Selected ${usn}. Enter password cmrit@123 and submit to sign in.`);
    passwordInputRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(() => passwordInputRef.current?.focus(), 180);
  };

  const handleLogout = () => {
    sessionStorage.removeItem(SESSION_KEY);
    setLoggedUsn("");
    setLoginPassword("");
    setLoginError(null);
    setLoginHint("");
    setActiveTab("workspace");
    setLastReview(null);
  };

  const applyPrompt = (prompt) => {
    setActivePromptId(prompt.id);
    setRoomId(prompt.roomId);
    setMethodCategory(prompt.method);
    setTitle(prompt.title);
    setBlogText(prompt.body);
    setEstimatedKwh(prompt.kwh);
  };

  const toggleCheer = (contributionId) => {
    setCheers((prev) => {
      const next = { ...prev, [contributionId]: (prev[contributionId] || 0) + 1 };
      try {
        localStorage.setItem(CHEER_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore quota failure
      }
      return next;
    });
  };

  const myContributions = useMemo(
    () => allContributions.filter((c) => c.usn === activeStudent?.usn),
    [allContributions, activeStudent]
  );

  const liveFilteredBlogs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const filtered = allContributions.filter((c) => {
      if (liveUsnFilter !== "ALL" && c.usn !== liveUsnFilter) return false;
      if (liveStatusFilter === "recommended" && !c.in_college_recommendation_list) return false;
      if (liveStatusFilter === "claimable" && !(c.ai_status === "approved" && c.claim_status === "unclaimed")) return false;
      if (liveStatusFilter === "college_approved" && c.claim_status !== "college_approved") return false;
      if (liveStatusFilter === "needs_revision" && c.ai_status !== "needs_revision") return false;
      if (q) {
        const hay = `${c.title} ${c.blog_text} ${c.usn} ${c.student_name} ${c.room_id} ${c.method_category}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const sorted = [...filtered];
    if (liveSort === "points") {
      sorted.sort((a, b) => (b.suggested_points || 0) - (a.suggested_points || 0));
    } else if (liveSort === "kwh") {
      sorted.sort((a, b) => (b.estimated_kwh_saved || 0) - (a.estimated_kwh_saved || 0));
    } else {
      sorted.sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
    }
    return sorted;
  }, [allContributions, liveUsnFilter, liveStatusFilter, searchQuery, liveSort]);

  const totalKwhSavedCommunity = useMemo(
    () =>
      allContributions
        .filter((c) => c.ai_status === "approved" && typeof c.estimated_kwh_saved === "number")
        .reduce((sum, c) => sum + c.estimated_kwh_saved, 0),
    [allContributions]
  );

  const handleFilePick = async (event) => {
    const picked = Array.from(event.target.files || []);
    if (!picked.length) return;
    setError(null);
    try {
      const next = [];
      for (const file of picked.slice(0, 3 - attachments.length)) {
        if (file.size > 2_000_000) {
          throw new Error(`${file.name} exceeds 2 MB attachment limit.`);
        }
        const data_base64 = await fileToBase64(file);
        next.push({
          filename: file.name,
          content_type: file.type || "application/octet-stream",
          size_bytes: file.size,
          data_base64,
        });
      }
      setAttachments((prev) => [...prev, ...next].slice(0, 3));
    } catch (err) {
      setError(err.message || "Unable to read attachment.");
    } finally {
      event.target.value = "";
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!activeStudent) return;
    setSubmitting(true);
    setError(null);
    try {
      const payload = {
        usn: activeStudent.usn,
        room_id: roomId,
        method_category: methodCategory,
        title: title.trim(),
        blog_text: blogText.trim(),
        attachments: attachments.map(({ filename, content_type, data_base64 }) => ({
          filename,
          content_type,
          data_base64,
        })),
      };
      if (estimatedKwh !== "" && Number(estimatedKwh) >= 0) {
        payload.estimated_kwh_saved = Number(estimatedKwh);
      }

      const res = await submitContribution(payload);
      setLastReview({
        message: res.data.message,
        contribution: res.data.contribution,
      });
      setTitle("");
      setBlogText("");
      setEstimatedKwh("");
      setAttachments([]);
      setActivePromptId("");
      await loadAll(true);
    } catch (err) {
      setError(err.message || "Failed to submit sustainability blog.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleClaim = async (contribution) => {
    setActionBusyId(contribution.contribution_id);
    setError(null);
    try {
      const res = await claimContribution(contribution.contribution_id, contribution.usn);
      setLastReview({
        message: res.data.message,
        contribution: res.data.contribution,
      });
      await loadAll(true);
    } catch (err) {
      setError(err.message || "Unable to claim VTU activity points.");
    } finally {
      setActionBusyId(null);
    }
  };

  const handleCollegeApprove = async (contribution) => {
    setActionBusyId(contribution.contribution_id);
    setError(null);
    try {
      const res = await approveContribution(contribution.contribution_id);
      setLastReview({
        message: res.data.message,
        contribution: res.data.contribution,
      });
      await loadAll(true);
    } catch (err) {
      setError(err.message || "Unable to approve college recommendation.");
    } finally {
      setActionBusyId(null);
    }
  };

  if (loading && !data) {
    return <LoadingSpinner label="Loading VTU Student Activity Portal..." />;
  }

  // ==================== LANDING LOGIN VIEW ====================
  if (!activeStudent) {
    return (
      <>
        <ErrorBanner message={error} onRetry={() => loadAll()} />
        {!error && warning && <ErrorBanner message={warning} variant="warn" onRetry={() => loadAll()} />}

        <section className="landing-hero">
          <div className="hero-grid">
            <div>
              <div className="hero-kicker">
                <GraduationCap size={14} />
                <span>VTU 100 Activity Points · CMRIT Student Portal</span>
              </div>
              <h2 className="hero-title">
                Student Green Contributions &amp; <span>VTU Credit Claims</span>
              </h2>
              <p className="hero-lead">
                Sign in with your VTU USN to track your <strong>100-activity-point goal</strong>, use
                guided sustainability writing prompts with photo/log proof, get instant{" "}
                <strong>DeepSeek AI review</strong>, and join the{" "}
                <strong>College Recommendation Approval List</strong>.
              </p>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleLogin(loginInputUsn, loginPassword, "workspace");
                }}
                className="card"
                style={{
                  padding: "18px",
                  display: "flex",
                  flexDirection: "column",
                  gap: "12px",
                  borderColor: "#9dd8b8",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                  <strong style={{ color: "#133a2b", fontSize: "0.94rem", display: "inline-flex", alignItems: "center", gap: "7px" }}>
                    <LogIn size={16} color="#16a34a" />
                    <span>CMRIT Student Sign-In</span>
                  </strong>
                  <span className="badge badge-ok">Password Protected</span>
                </div>

                <div className="grid-2" style={{ gap: "12px" }}>
                  <label className="control-field">
                    <span>Student USN</span>
                    <input
                      type="text"
                      placeholder="e.g. 1CR25CS105"
                      value={loginInputUsn}
                      onChange={(e) => {
                        setLoginInputUsn(e.target.value.toUpperCase());
                        setLoginError(null);
                      }}
                      className="mono"
                      style={{ width: "100%", fontWeight: 700 }}
                      autoComplete="username"
                    />
                  </label>

                  <label className="control-field">
                    <span>Portal Password</span>
                    <div style={{ display: "flex", gap: "6px" }}>
                      <input
                        ref={passwordInputRef}
                        type={showPassword ? "text" : "password"}
                        placeholder="Enter password (cmrit@123)"
                        value={loginPassword}
                        onChange={(e) => {
                          setLoginPassword(e.target.value);
                          setLoginError(null);
                        }}
                        style={{ flex: 1, minWidth: 0 }}
                        autoComplete="current-password"
                      />
                      <button
                        type="button"
                        className="btn"
                        style={{ height: "var(--control-height)" }}
                        onClick={() => setShowPassword((prev) => !prev)}
                      >
                        {showPassword ? "Hide" : "Show"}
                      </button>
                    </div>
                  </label>
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
                  <span className="card-desc">
                    Demo password: <code className="mono">cmrit@123</code>
                  </span>
                  <button type="submit" className="btn-sih-primary" disabled={loggingIn}>
                    <span>{loggingIn ? "Signing In..." : "Enter Student Dashboard"}</span>
                    <ArrowRight size={15} />
                  </button>
                </div>

                {loginHint && !loginError && (
                  <div style={{ fontSize: "0.78rem", color: "#15803d", fontWeight: 600 }}>
                    {loginHint}
                  </div>
                )}

                {loginError && (
                  <div style={{ fontSize: "0.8rem", color: "#b91c1c", fontWeight: 600 }}>
                    {loginError}
                  </div>
                )}

                <div style={{ fontSize: "0.77rem", color: "var(--text-secondary)", display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap", paddingTop: "4px", borderTop: "1px solid #e6f2ec" }}>
                  <span>Select USN:</span>
                  {students.map((s) => (
                    <button
                      key={s.usn}
                      type="button"
                      className={`btn-filter-pill ${loginInputUsn === s.usn ? "active" : ""}`}
                      onClick={() => selectAccountForLogin(s.usn, "workspace")}
                    >
                      <span className="mono">{s.usn}</span>
                      <span>({s.total_points}/100)</span>
                    </button>
                  ))}
                </div>
              </form>
            </div>

            <div className="sih-statement-box">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                <div>
                  <div style={{ fontSize: "1rem", fontWeight: 700, color: "#133a2b" }}>
                    Live Campus Sustainability Summary
                  </div>
                  <div className="card-desc">Real-time state from backend VTU repository</div>
                </div>
                <span className="sih-ribbon">DeepSeek Verified</span>
              </div>

              <div className="sih-stat-grid">
                <div className="sih-stat-cell">
                  <div className="sih-stat-num">{students.length}</div>
                  <div className="sih-stat-label">Registered VTU Students</div>
                </div>
                <div className="sih-stat-cell">
                  <div className="sih-stat-num">{recommendedList.length}</div>
                  <div className="sih-stat-label">College Recommended Blogs</div>
                </div>
                <div className="sih-stat-cell">
                  <div className="sih-stat-num">{totalKwhSavedCommunity.toFixed(1)}</div>
                  <div className="sih-stat-label">Reported kWh Saved</div>
                </div>
                <div className="sih-stat-cell">
                  <div className="sih-stat-num">100</div>
                  <div className="sih-stat-label">VTU Points Required</div>
                </div>
              </div>

              <div style={{ marginTop: "12px", fontSize: "0.77rem", color: "var(--text-secondary)", display: "flex", alignItems: "center", gap: "7px" }}>
                <ShieldCheck size={15} color="#16a34a" style={{ flexShrink: 0 }} />
                <span>
                  Opt-in student logs only; campus telemetry uses strictly anonymous occupancy.
                </span>
              </div>
            </div>
          </div>
        </section>

        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Registered VTU Student Profiles</h2>
              <p className="card-desc">
                Select any student profile to pre-fill USN, view activity point progress, or jump to the Live Feed after login.
              </p>
            </div>
          </div>

          <div className="vtu-students-grid">
            {students.map((s) => {
              const pct = Math.min(100, Math.round((s.total_points / s.required_points) * 100));
              return (
                <div key={s.usn} className="vtu-student-card">
                  <div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" }}>
                      <strong className="mono" style={{ fontSize: "0.96rem", color: "#133a2b" }}>
                        {s.usn}
                      </strong>
                      <span className={`badge ${s.graduation_ready ? "badge-ok" : s.approved_unclaimed_points > 0 ? "badge-medium" : "badge-low"}`}>
                        {s.graduation_ready ? "100/100" : `${s.shortfall_points} short`}
                      </span>
                    </div>
                    <div style={{ fontWeight: 700, color: "#1d4536", marginTop: "6px", fontSize: "0.92rem" }}>
                      {s.name}
                    </div>
                    <div className="card-desc" style={{ fontSize: "0.74rem" }}>
                      {s.department} · Sem {s.semester}
                    </div>
                  </div>

                  <div>
                    <div style={{ height: "7px", borderRadius: "999px", background: "#dcece3", overflow: "hidden", marginBottom: "8px" }}>
                      <div
                        style={{
                          width: `${pct}%`,
                          height: "100%",
                          background: s.graduation_ready ? "#15803d" : "#22c55e",
                        }}
                      />
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                      <span>Earned: <strong className="num">{s.total_points}/100</strong></span>
                      {s.approved_unclaimed_points > 0 && (
                        <span style={{ color: "#b45309", fontWeight: 700 }}>
                          +{s.approved_unclaimed_points} claimable
                        </span>
                      )}
                    </div>
                  </div>

                  <div style={{ display: "flex", gap: "8px" }}>
                    <button
                      type="button"
                      className="btn-sih-primary"
                      style={{ flex: 1, height: "34px", fontSize: "0.78rem" }}
                      onClick={() => selectAccountForLogin(s.usn, "workspace")}
                    >
                      <span>Sign In</span>
                      <ArrowRight size={13} />
                    </button>
                    <button
                      type="button"
                      className="btn"
                      style={{ height: "34px" }}
                      onClick={() => selectAccountForLogin(s.usn, "live")}
                      title="Sign in to Live Blogs Feed"
                    >
                      <Radio size={14} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </>
    );
  }

  // ==================== SIGNED-IN INDIVIDUAL STUDENT PORTAL ====================
  const donutLabels = ["Base Points", "Claimed CampusPulse", "AI Approved (Unclaimed)", "Shortfall to 100"];
  const donutValues = [
    activeStudent.base_points,
    activeStudent.claimed_points,
    activeStudent.approved_unclaimed_points,
    Math.max(0, activeStudent.required_points - activeStudent.total_points - activeStudent.approved_unclaimed_points),
  ];

  return (
    <>
      <ErrorBanner message={error} onRetry={() => loadAll()} />
      {!error && warning && <ErrorBanner message={warning} variant="warn" onRetry={() => loadAll()} />}

      <div className="card card-soft card-compact">
        <div className="inline-controls-strip">
          <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
            <div style={{ width: "40px", height: "40px", borderRadius: "10px", background: "#dcfce7", color: "#15803d", display: "grid", placeItems: "center", flexShrink: 0 }}>
              <UserCheck size={20} />
            </div>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                <strong style={{ fontSize: "1.02rem", color: "#133a2b" }}>{activeStudent.name}</strong>
                <span className="badge badge-ok mono">{activeStudent.usn}</span>
                <span className={`badge ${activeStudent.graduation_ready ? "badge-ok" : "badge-medium"}`}>
                  {activeStudent.graduation_ready
                    ? "VTU 100-Pt Target Met"
                    : `${activeStudent.shortfall_points} pts short of 100`}
                </span>
              </div>
              <div className="card-desc">
                {activeStudent.department} · Semester {activeStudent.semester}
              </div>
            </div>
          </div>

          <div className="toolbar">
            <select
              aria-label="Quick switch student USN"
              value={activeStudent.usn}
              onChange={(e) => handleSwitchLoggedStudent(e.target.value)}
            >
              {students.map((s) => (
                <option key={s.usn} value={s.usn}>
                  {s.usn} — {s.name} ({s.total_points}/100)
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn-sih-pill"
              onClick={handleLogout}
            >
              <LogOut size={14} />
              <span>Log Out</span>
            </button>
          </div>
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
          <div className="btn-group" role="tablist" aria-label="Student Portal Tabs">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "workspace"}
              className={activeTab === "workspace" ? "active" : ""}
              onClick={() => setActiveTab("workspace")}
            >
              My Dashboard &amp; Prompts ({myContributions.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "live"}
              className={activeTab === "live" ? "active" : ""}
              onClick={() => setActiveTab("live")}
            >
              Live Blogs Feed ({allContributions.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "recommendations"}
              className={activeTab === "recommendations" ? "active" : ""}
              onClick={() => setActiveTab("recommendations")}
            >
              College Recommendations ({recommendedList.length})
            </button>
          </div>

          <span className="card-desc" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
            <ShieldCheck size={14} color="#16a34a" />
            <span>DeepSeek AI pre-screens · Faculty verifies official VTU credits</span>
          </span>
        </div>
      </div>

      <div className="grid-kpi">
        <KpiCard
          label={`${activeStudent.usn} Earned Points`}
          value={`${activeStudent.total_points} / ${activeStudent.required_points}`}
          subtitle={`Base ${activeStudent.base_points} + Claimed ${activeStudent.claimed_points}`}
          icon={Award}
          tone={activeStudent.graduation_ready ? "green" : "teal"}
        />
        <KpiCard
          label="Shortfall to Graduate"
          value={activeStudent.graduation_ready ? "0 pts (Complete)" : `${activeStudent.shortfall_points} pts needed`}
          subtitle={activeStudent.graduation_ready ? "VTU 100-point goal satisfied" : "Claim approved blogs or write a log"}
          icon={GraduationCap}
          tone={activeStudent.graduation_ready ? "green" : "amber"}
        />
        <KpiCard
          label="Ready to Claim"
          value={`+${activeStudent.approved_unclaimed_points} pts`}
          subtitle="Approved & waiting to be claimed"
          icon={Sparkles}
          tone="blue"
        />
        <KpiCard
          label="My Logged Contributions"
          value={myContributions.length}
          subtitle={`${activeStudent.approved_count} AI-approved · ${activeStudent.claimed_count} claimed`}
          icon={BookOpen}
          tone="green"
        />
      </div>

      {lastReview && (
        <div
          className="card card-compact"
          style={{
            borderColor: lastReview.contribution.ai_status === "approved" ? "#4ade80" : "#fbbf24",
            background: lastReview.contribution.ai_status === "approved" ? "#eefaf3" : "#fffbeb",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              {lastReview.contribution.ai_status === "approved" ? (
                <CheckCircle2 size={17} color="#15803d" />
              ) : (
                <AlertCircle size={17} color="#b45309" />
              )}
              <strong style={{ fontSize: "0.9rem" }}>{lastReview.message}</strong>
            </div>
            <span className="badge badge-ok mono">Reviewer: {lastReview.contribution.ai_reviewer}</span>
          </div>
          <p className="card-desc" style={{ marginTop: "6px", color: "#133a2b" }}>
            {lastReview.contribution.ai_review_feedback}
          </p>
        </div>
      )}

      {/* ==================== TAB 1: WORKSPACE & PROMPTS ==================== */}
      {activeTab === "workspace" && (
        <>
          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">My VTU 100-Point Breakdown ({activeStudent.usn})</h2>
                  <p className="card-desc">Earned, claimable, and remaining shortfall segments</p>
                </div>
              </div>
              <Plot
                data={[
                  {
                    type: "pie",
                    hole: 0.58,
                    labels: donutLabels,
                    values: donutValues,
                    marker: { colors: ["#15803d", "#22c55e", "#f59e0b", "#dcece3"] },
                    textinfo: "value+percent",
                    hovertemplate: "%{label}: %{value} pts (%{percent})<extra></extra>",
                  },
                ]}
                layout={{
                  ...BASE_PLOT_LAYOUT,
                  height: 295,
                  margin: { t: 10, r: 10, b: 56, l: 10 },
                  hovermode: "closest",
                  showlegend: true,
                  legend: { orientation: "h", y: -0.08, x: 0 },
                }}
                config={BASE_PLOT_CONFIG}
                useResizeHandler
                style={{ width: "100%", height: "295px" }}
              />
            </div>

            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Classmates VTU Leaderboard (Target: 100 pts)</h2>
                  <p className="card-desc">Earned vs. claimable VTU credits across cohort</p>
                </div>
              </div>
              <Plot
                data={[
                  {
                    type: "bar",
                    name: "Earned Points",
                    x: students.map((s) => s.usn),
                    y: students.map((s) => s.total_points),
                    marker: {
                      color: students.map((s) => (s.usn === activeStudent.usn ? "#15803d" : "#4ade80")),
                    },
                  },
                  {
                    type: "bar",
                    name: "Ready to Claim",
                    x: students.map((s) => s.usn),
                    y: students.map((s) => s.approved_unclaimed_points),
                    marker: { color: "#f59e0b" },
                  },
                ]}
                layout={{
                  ...BASE_PLOT_LAYOUT,
                  height: 295,
                  barmode: "stack",
                  margin: { t: 40, r: 16, b: 44, l: 46 },
                  yaxis: { title: "VTU Points", range: [0, 115], gridcolor: "#e2f0e8" },
                  shapes: [
                    {
                      type: "line",
                      x0: -0.5,
                      x1: students.length - 0.5,
                      y0: 100,
                      y1: 100,
                      line: { color: "#0f766e", width: 2, dash: "dash" },
                    },
                  ],
                  legend: { orientation: "h", y: 1.15, x: 0 },
                }}
                config={BASE_PLOT_CONFIG}
                useResizeHandler
                style={{ width: "100%", height: "295px" }}
              />
            </div>
          </div>

          <div className="grid-2">
            <form className="card" onSubmit={handleSubmit} style={{ gap: "12px" }}>
              <div className="card-header" style={{ marginBottom: 0 }}>
                <div>
                  <h2 className="card-title">Write Sustainability Blog with Prompts</h2>
                  <p className="card-desc">
                    Pick a starter prompt or write custom actions, attach proof, and run DeepSeek AI review.
                  </p>
                </div>
                <FileText size={17} color="#16a34a" />
              </div>

              <div className="sub-tile">
                <div style={{ fontSize: "0.76rem", fontWeight: 700, color: "#133a2b", marginBottom: "8px" }}>
                  Guided Prompts (click to auto-fill draft):
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
                  {WRITING_PROMPTS.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      className={`btn-filter-pill ${activePromptId === p.id ? "active" : ""}`}
                      onClick={() => applyPrompt(p)}
                    >
                      <Sparkles size={12} />
                      <span>{p.label}</span>
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid-2" style={{ gap: "12px" }}>
                <label className="control-field">
                  <span>Campus Room</span>
                  <select value={roomId} onChange={(e) => setRoomId(e.target.value)}>
                    {rooms.length ? (
                      rooms.map((r) => (
                        <option key={r.room_id} value={r.room_id}>
                          {r.room_id} ({r.building_id} · {r.room_type})
                        </option>
                      ))
                    ) : (
                      <option value="R001">R001 (B01 · classroom)</option>
                    )}
                  </select>
                </label>

                <label className="control-field">
                  <span>Sustainable Method</span>
                  <select value={methodCategory} onChange={(e) => setMethodCategory(e.target.value)}>
                    {METHODS.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <label className="control-field">
                <span>Blog Title</span>
                <input
                  type="text"
                  required
                  minLength={4}
                  placeholder="Describe your electricity-saving contribution..."
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>

              <label className="control-field">
                <span>Electricity Saved &amp; Sustainable Actions Taken</span>
                <textarea
                  required
                  minLength={15}
                  rows={4}
                  placeholder="Include exact room/equipment units, time window, and attach a photo/log for verification."
                  value={blogText}
                  onChange={(e) => setBlogText(e.target.value)}
                  style={{ width: "100%", resize: "vertical" }}
                />
              </label>

              <div className="grid-2" style={{ gap: "12px", alignItems: "end" }}>
                <label className="control-field">
                  <span>Est. Energy Saved (kWh, optional)</span>
                  <input
                    type="number"
                    min="0"
                    step="0.1"
                    placeholder="e.g. 3.5"
                    value={estimatedKwh}
                    onChange={(e) => setEstimatedKwh(e.target.value)}
                  />
                </label>

                <label
                  className="btn-sih-navy"
                  style={{ borderStyle: "dashed", justifyContent: "center" }}
                >
                  <Paperclip size={15} />
                  <span>Attach Proof ({attachments.length}/3)</span>
                  <input
                    type="file"
                    multiple
                    accept=".png,.jpg,.jpeg,.webp,.pdf,.txt,.csv,.md"
                    onChange={handleFilePick}
                    style={{ display: "none" }}
                  />
                </label>
              </div>

              {attachments.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                  {attachments.map((att, idx) => (
                    <span key={`${att.filename}-${idx}`} className="badge badge-ok">
                      <span>{att.filename} ({Math.max(1, Math.round(att.size_bytes / 1024))} KB)</span>
                      <button
                        type="button"
                        onClick={() => setAttachments((prev) => prev.filter((_, i) => i !== idx))}
                        style={{ background: "none", border: "none", padding: 0, cursor: "pointer", color: "inherit" }}
                        aria-label={`Remove ${att.filename}`}
                      >
                        <Trash2 size={12} />
                      </button>
                    </span>
                  ))}
                </div>
              )}

              <button type="submit" className="btn-sih-primary" disabled={submitting} style={{ marginTop: "auto" }}>
                <Send size={15} />
                <span>{submitting ? "Reviewing via DeepSeek AI..." : "Submit Blog for DeepSeek AI Review"}</span>
              </button>
            </form>

            <div className="card" style={{ gap: "12px" }}>
              <div className="card-header" style={{ marginBottom: 0 }}>
                <div>
                  <h2 className="card-title">{activeStudent.usn} Submissions &amp; Claims</h2>
                  <p className="card-desc">
                    Claim DeepSeek-approved entries here toward your 100 VTU points.
                  </p>
                </div>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => setActiveTab("live")}
                >
                  <span>Live Feed</span>
                  <ArrowRight size={13} />
                </button>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: "10px", maxHeight: "485px", overflowY: "auto", paddingRight: "4px" }}>
                {myContributions.length === 0 ? (
                  <p className="card-desc">No blogs submitted under {activeStudent.usn} yet. Pick a prompt on the left to post your first contribution.</p>
                ) : (
                  myContributions.map((item) => {
                    const badge = approvalBadge(item.claim_status, item.ai_status);
                    const canClaim =
                      item.ai_status === "approved" &&
                      item.claim_status === "unclaimed" &&
                      activeStudent.shortfall_points > 0;
                    return (
                      <div
                        key={item.contribution_id}
                        className="sub-tile"
                        style={{
                          background: item.ai_status === "approved" ? "var(--bg-subtle)" : "#fffdf5",
                          borderColor: item.ai_status === "approved" ? "var(--border-color)" : "#fde68a",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "8px", flexWrap: "wrap" }}>
                          <strong style={{ color: "#133a2b", fontSize: "0.9rem" }}>{item.title}</strong>
                          <span className={badge.cls}>
                            {item.ai_status === "approved" ? `+${item.suggested_points} pts · ` : ""}
                            {badge.label}
                          </span>
                        </div>
                        <div className="vtu-blog-meta" style={{ margin: "4px 0 6px" }}>
                          <span className="mono">{item.room_id} ({item.building_id})</span>
                          <span>·</span>
                          <span>{item.method_category}</span>
                          {item.estimated_kwh_saved ? (
                            <>
                              <span>·</span>
                              <span>Est. {item.estimated_kwh_saved} kWh saved</span>
                            </>
                          ) : null}
                        </div>
                        <p style={{ margin: "0 0 8px", fontSize: "0.82rem", color: "var(--text-secondary)", lineHeight: 1.5 }}>
                          {item.blog_text}
                        </p>
                        <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)", background: "#eaf7f0", padding: "7px 10px", borderRadius: "8px" }}>
                          <strong>AI ({item.ai_reviewer}):</strong> {item.ai_review_feedback}
                        </div>
                        {canClaim && (
                          <button
                            type="button"
                            className="btn-sih-primary"
                            style={{ marginTop: "8px", height: "33px", fontSize: "0.79rem" }}
                            disabled={actionBusyId === item.contribution_id}
                            onClick={() => handleClaim(item)}
                          >
                            <Award size={14} />
                            <span>Claim +{item.suggested_points} VTU Points ({activeStudent.shortfall_points} short)</span>
                          </button>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </div>
        </>
      )}

      {/* ==================== TAB 2: LIVE CAMPUS BLOG FEED ==================== */}
      {activeTab === "live" && (
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title" style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
                <Radio size={17} color="#16a34a" />
                <span>Live Student Sustainability Blogs ({liveFilteredBlogs.length})</span>
              </h2>
              <p className="card-desc">
                Real-time student feed with DeepSeek review verdicts, proof previews, and peer support.
              </p>
            </div>
            <div className="toolbar">
              <label className="control-inline" style={{ cursor: "pointer", fontWeight: 500 }}>
                <input
                  type="checkbox"
                  checked={autoRefreshLive}
                  onChange={(e) => setAutoRefreshLive(e.target.checked)}
                />
                <span>Auto-Refresh (10s)</span>
              </label>
              <button
                type="button"
                className="btn"
                onClick={() => loadAll(true)}
              >
                <RefreshCw size={14} />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          <div className="inline-controls-strip">
            <div className="toolbar">
              <div className="search-field">
                <Search size={15} className="search-field-icon" />
                <input
                  type="search"
                  placeholder="Search blog, room, method, USN..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>

              <select value={liveUsnFilter} onChange={(e) => setLiveUsnFilter(e.target.value)}>
                <option value="ALL">All Students (4 USNs)</option>
                {students.map((s) => (
                  <option key={s.usn} value={s.usn}>
                    {s.usn} ({s.name})
                  </option>
                ))}
              </select>

              <select value={liveSort} onChange={(e) => setLiveSort(e.target.value)}>
                <option value="newest">Sort: Newest First</option>
                <option value="points">Sort: Highest VTU Points</option>
                <option value="kwh">Sort: Most kWh Saved</option>
              </select>
            </div>

            <div className="btn-group">
              {[
                ["all", "All"],
                ["recommended", "Recommended"],
                ["claimable", "Claimable"],
                ["college_approved", "College Approved"],
                ["needs_revision", "Needs Revision"],
              ].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={liveStatusFilter === key ? "active" : ""}
                  onClick={() => setLiveStatusFilter(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="vtu-blogs-grid">
            {liveFilteredBlogs.length === 0 ? (
              <p className="card-desc">No student blogs match your current filter.</p>
            ) : (
              liveFilteredBlogs.map((item) => {
                const badge = approvalBadge(item.claim_status, item.ai_status);
                const isExpanded = expandedBlogId === item.contribution_id;
                const owner = students.find((s) => s.usn === item.usn);
                const canClaim =
                  item.ai_status === "approved" &&
                  item.claim_status === "unclaimed" &&
                  item.usn === activeStudent.usn &&
                  activeStudent.shortfall_points > 0;
                const canApprove =
                  item.ai_status === "approved" && item.claim_status !== "college_approved";

                return (
                  <article
                    key={item.contribution_id}
                    className={`vtu-blog-card ${item.ai_status === "approved" ? "" : "needs-revision"}`}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "8px" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                        <span className="badge badge-ok mono">{item.usn}</span>
                        <strong style={{ color: "#133a2b", fontSize: "0.88rem" }}>{item.student_name}</strong>
                      </div>
                      <span className={badge.cls}>{badge.label}</span>
                    </div>

                    <h3 style={{ margin: 0, fontSize: "0.98rem", color: "#133a2b", lineHeight: 1.38 }}>
                      {item.title}
                    </h3>

                    <div className="vtu-blog-meta">
                      <span className="mono">{item.room_id} ({item.building_id})</span>
                      <span>·</span>
                      <span>{item.method_category}</span>
                      {item.estimated_kwh_saved !== null && item.estimated_kwh_saved !== undefined && (
                        <>
                          <span>·</span>
                          <strong style={{ color: "#15803d" }}>~{item.estimated_kwh_saved} kWh</strong>
                        </>
                      )}
                      {item.ai_status === "approved" && (
                        <>
                          <span>·</span>
                          <strong style={{ color: "#133a2b" }}>+{item.suggested_points} pts</strong>
                        </>
                      )}
                    </div>

                    <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.55 }}>
                      {item.blog_text}
                    </p>

                    {item.attachments?.length > 0 && (
                      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                          {item.attachments.map((att) => (
                            <a
                              key={att.attachment_id}
                              href={resolveApiUrl(att.url)}
                              target="_blank"
                              rel="noreferrer"
                              className="badge badge-low"
                              style={{ textDecoration: "none" }}
                            >
                              <Paperclip size={11} />
                              <span>{att.filename}</span>
                            </a>
                          ))}
                        </div>

                        {isExpanded &&
                          item.attachments.map((att) =>
                            isImageAttachment(att) ? (
                              <img
                                key={att.attachment_id}
                                src={resolveApiUrl(att.url)}
                                alt={att.filename}
                                style={{ maxHeight: "180px", borderRadius: "10px", objectFit: "cover", border: "1px solid var(--border-color)" }}
                              />
                            ) : att.text_excerpt ? (
                              <pre
                                key={att.attachment_id}
                                className="mono"
                                style={{
                                  margin: 0,
                                  padding: "9px 11px",
                                  borderRadius: "8px",
                                  background: "var(--bg-subtle)",
                                  border: "1px solid var(--border-color)",
                                  fontSize: "0.74rem",
                                  whiteSpace: "pre-wrap",
                                  color: "#1d4536",
                                }}
                              >
                                {att.text_excerpt}
                              </pre>
                            ) : null
                          )}
                      </div>
                    )}

                    <div
                      style={{
                        padding: "9px 11px",
                        borderRadius: "10px",
                        background: item.ai_status === "approved" ? "#eaf7f0" : "#fef3c7",
                        fontSize: "0.78rem",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: "6px", fontWeight: 700, color: "#133a2b" }}>
                        {item.ai_status === "approved" ? (
                          <Sparkles size={13} color="#15803d" />
                        ) : (
                          <XCircle size={13} color="#b45309" />
                        )}
                        <span>DeepSeek ({item.ai_reviewer}): {item.ai_impact_summary}</span>
                      </div>
                      <div style={{ marginTop: "3px", color: "var(--text-secondary)" }}>{item.ai_review_feedback}</div>
                    </div>

                    <div className="vtu-blog-footer">
                      <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                        <button
                          type="button"
                          className="btn-filter-pill"
                          onClick={() => toggleCheer(item.contribution_id)}
                        >
                          <Heart size={13} color="#16a34a" />
                          <span>Support ({cheers[item.contribution_id] || 0})</span>
                        </button>
                        {item.attachments?.length > 0 && (
                          <button
                            type="button"
                            className="btn-filter-pill"
                            onClick={() => setExpandedBlogId(isExpanded ? null : item.contribution_id)}
                          >
                            <span>{isExpanded ? "Hide Proof" : "Preview Proof"}</span>
                          </button>
                        )}
                      </div>

                      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                        {canClaim && (
                          <button
                            type="button"
                            className="btn-sih-primary"
                            style={{ height: "31px", padding: "0 11px", fontSize: "0.76rem" }}
                            disabled={actionBusyId === item.contribution_id}
                            onClick={() => handleClaim(item)}
                          >
                            <Award size={13} />
                            <span>Claim +{item.suggested_points} ({owner?.shortfall_points} short)</span>
                          </button>
                        )}
                        {canApprove && (
                          <button
                            type="button"
                            className="btn btn-sm"
                            disabled={actionBusyId === item.contribution_id}
                            onClick={() => handleCollegeApprove(item)}
                          >
                            <CheckCircle2 size={13} />
                            <span>Approve</span>
                          </button>
                        )}
                      </div>
                    </div>
                  </article>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* ==================== TAB 3: COLLEGE RECOMMENDATION APPROVAL LIST ==================== */}
      {activeTab === "recommendations" && (
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">College Recommendation List (DeepSeek Approved for VTU)</h2>
              <p className="card-desc">
                All AI-approved student initiatives eligible for activity-point claims and faculty coordinator sign-off.
              </p>
            </div>
            <span className="badge badge-ok">{recommendedList.length} Recommended Actions</span>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>USN / Student</th>
                  <th>Room</th>
                  <th>Initiative &amp; Reason</th>
                  <th>VTU Points</th>
                  <th>Proof</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {recommendedList.map((item) => {
                  const badge = approvalBadge(item.claim_status, item.ai_status);
                  const canClaim =
                    item.claim_status === "unclaimed" &&
                    item.usn === activeStudent.usn &&
                    activeStudent.shortfall_points > 0;
                  const canApprove = item.claim_status !== "college_approved";
                  return (
                    <tr key={item.contribution_id}>
                      <td>
                        <strong className="mono">{item.usn}</strong>
                        <div className="card-desc" style={{ fontSize: "0.74rem" }}>{item.student_name}</div>
                      </td>
                      <td className="mono">{item.room_id} ({item.building_id})</td>
                      <td>
                        <strong style={{ fontSize: "0.85rem" }}>{item.title}</strong>
                        <div className="card-desc" style={{ fontSize: "0.75rem" }}>{item.recommendation_reason}</div>
                      </td>
                      <td>
                        <span className="badge badge-ok">+{item.suggested_points} pts</span>
                      </td>
                      <td>
                        {item.attachments?.length ? (
                          item.attachments.map((att) => (
                            <a key={att.attachment_id} href={resolveApiUrl(att.url)} target="_blank" rel="noreferrer" className="card-desc" style={{ color: "#15803d", fontWeight: 600 }}>
                              {att.filename}
                            </a>
                          ))
                        ) : (
                          <span className="card-desc">—</span>
                        )}
                      </td>
                      <td><span className={badge.cls}>{badge.label}</span></td>
                      <td>
                        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                          {canClaim && (
                            <button
                              type="button"
                              className="btn-sih-primary"
                              style={{ height: "30px", padding: "0 10px", fontSize: "0.74rem" }}
                              disabled={actionBusyId === item.contribution_id}
                              onClick={() => handleClaim(item)}
                            >
                              Claim
                            </button>
                          )}
                          {canApprove && (
                            <button
                              type="button"
                              className="btn btn-sm"
                              disabled={actionBusyId === item.contribution_id}
                              onClick={() => handleCollegeApprove(item)}
                            >
                              Approve
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </>
  );
}
