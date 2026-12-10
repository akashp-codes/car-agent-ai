
import { useEffect, useState } from "react";
import SupportDashboard from "./SupportDashboard.jsx";

const API_URL = import.meta.env.VITE_API_BASE_URL ?? "";
const CUSTOMER_SESSION_KEY = "car_agent_customer_session";

const CAPABILITIES = [
  {
    id: "sales",
    number: "01",
    icon: "🚘",
    title: "Sales & Product Assistance",
    subtitle: "Find your perfect vehicle",
    description:
      "Explore Tata Motors passenger vehicles, compare specifications, discover features and find the right vehicle for your needs.",
    features: ["Vehicle discovery", "Variant comparisons", "Engine specifications"],
  },
  {
    id: "service",
    number: "02",
    icon: "🔧",
    title: "Service & Customer Support",
    subtitle: "Care beyond the drive",
    description:
      "Get assistance with vehicle maintenance, service information, ownership support and customer enquiries.",
    features: ["Service guidance", "Maintenance support", "Customer assistance"],
  },
  {
    id: "knowledge",
    number: "03",
    icon: "📚",
    title: "Knowledge & FAQ",
    subtitle: "Information you can trust",
    description:
      "Find answers to vehicle-related questions using information retrieved from available vehicle documents.",
    features: ["Vehicle documentation", "Technical information", "Frequently asked questions"],
  },
];

const SUGGESTIONS = [
  "What is the petrol engine specification of Tata Harrier?",
  "What is the maximum torque of the diesel engine?",
  "Which transmission options are available?",
  "I want to book a service appointment.",
  "I want to book a test drive.",
  "I want to register a complaint about my vehicle.",
];

export default function App() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [showDashboard, setShowDashboard] = useState(false);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [conversationId, setConversationId] = useState(null);

  const [customerToken, setCustomerToken] = useState("");
  const [customerProfile, setCustomerProfile] = useState(null);
  const [authName, setAuthName] = useState("");
  const [authPhone, setAuthPhone] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState("");
  const [otpChallengeId, setOtpChallengeId] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [developmentOtp, setDevelopmentOtp] = useState("");
  const [otpExpiresIn, setOtpExpiresIn] = useState(300);

  const clearCustomerSession = (message = "") => {
    setCustomerToken("");
    setCustomerProfile(null);
    setConversationId(null);
    setMessages([]);
    sessionStorage.removeItem(CUSTOMER_SESSION_KEY);
    if (message) {
      setAuthError(message);
    }
  };

  useEffect(() => {
    const saved = sessionStorage.getItem(CUSTOMER_SESSION_KEY);
    if (!saved) return;

    try {
      const parsed = JSON.parse(saved);
      if (!parsed?.access_token) {
        sessionStorage.removeItem(CUSTOMER_SESSION_KEY);
        return;
      }

      fetch(`${API_URL}/api/auth/customer/me`, {
        headers: {
          Authorization: `Bearer ${parsed.access_token}`,
          Accept: "application/json",
        },
      })
        .then(async (res) => {
          if (!res.ok) {
            throw new Error("Session expired");
          }
          const customer = await res.json();
          setCustomerToken(parsed.access_token);
          setCustomerProfile(customer);
        })
        .catch(() => {
          clearCustomerSession(
            "Your previous chat session expired. Please verify your details to continue."
          );
        });
    } catch {
      sessionStorage.removeItem(CUSTOMER_SESSION_KEY);
    }
  }, []);

  const handleCustomerStart = async (event) => {
    event.preventDefault();
    setAuthError("");
    setAuthLoading(true);

    try {
      const payload = {
        name: authName.trim(),
        phone: authPhone.trim(),
      };

      if (authEmail.trim()) {
        payload.email = authEmail.trim();
      }

      const response = await fetch(
        `${API_URL}/api/auth/customer/request-otp`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify(payload),
        }
      );

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        const detail = data?.detail;
        const message =
          typeof detail === "string"
            ? detail
            : Array.isArray(detail)
              ? detail.map((item) => item.msg || "Invalid input").join(", ")
              : `Unable to send OTP (${response.status}).`;

        throw new Error(message);
      }

      if (!data.challenge_id) {
        throw new Error("The server did not return an OTP challenge.");
      }

      setOtpChallengeId(data.challenge_id);
      setDevelopmentOtp(data.development_otp || "");
      setOtpExpiresIn(data.expires_in || 300);
      setOtpCode("");
      setAuthError("");
    } catch (err) {
      setAuthError(err.message || "Unable to request OTP.");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleVerifyOtp = async (event) => {
    event.preventDefault();
    setAuthError("");

    if (!otpChallengeId) {
      setAuthError("Please request an OTP first.");
      return;
    }

    setAuthLoading(true);

    try {
      const payload = {
        name: authName.trim(),
        phone: authPhone.trim(),
        challenge_id: otpChallengeId,
        otp: otpCode.trim(),
      };

      if (authEmail.trim()) {
        payload.email = authEmail.trim();
      }

      const response = await fetch(
        `${API_URL}/api/auth/customer/verify-otp`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify(payload),
        }
      );

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        const detail = data?.detail;
        const message =
          typeof detail === "string"
            ? detail
            : Array.isArray(detail)
              ? detail.map((item) => item.msg || "Invalid input").join(", ")
              : `OTP verification failed (${response.status}).`;

        throw new Error(message);
      }

      if (!data.access_token || !data.customer) {
        throw new Error("The server returned an incomplete customer session.");
      }

      setCustomerToken(data.access_token);
      setCustomerProfile(data.customer);
      setConversationId(null);
      setMessages([]);
      setQuestion("");
      setError("");

      sessionStorage.setItem(
        CUSTOMER_SESSION_KEY,
        JSON.stringify({ access_token: data.access_token })
      );

      setOtpChallengeId("");
      setOtpCode("");
      setDevelopmentOtp("");
      setAuthError("");
    } catch (err) {
      setAuthError(err.message || "Unable to verify OTP.");
    } finally {
      setAuthLoading(false);
    }
  };

  const scrollTo = (id) => {
    document.getElementById(id)?.scrollIntoView({
      behavior: "smooth",
    });
    setMobileMenuOpen(false);
  };

  const createConversation = async (activeToken) => {
    const sessionId =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `session_${Date.now()}_${Math.random().toString(36).slice(2)}`;

    const response = await fetch(`${API_URL}/api/conversations`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        Authorization: `Bearer ${activeToken}`,
      },
      body: JSON.stringify({
        session_id: sessionId,
        title: "Car Agent AI Chat",
      }),
    });

    if (response.status === 401) {
      clearCustomerSession(
        "Your chat session has expired. Please re-enter your details to continue."
      );
      throw new Error("Customer session expired.");
    }

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(
        `Unable to create conversation. Server returned ${response.status}. ${errorText}`
      );
    }

    const data = await response.json();

    if (!data.id) {
      throw new Error("The backend did not return a conversation ID.");
    }

    setConversationId(data.id);
    return data.id;
  };

  const askQuestion = async (text) => {
    const cleanQuestion = text.trim();

    if (!cleanQuestion || loading || !customerToken) return;

    setQuestion("");
    setError("");

    setMessages((previous) => [
      ...previous,
      { role: "user", content: cleanQuestion },
    ]);

    setLoading(true);

    try {
      let activeConversationId = conversationId;

      if (!activeConversationId) {
        activeConversationId = await createConversation(customerToken);
      }

      const response = await fetch(`${API_URL}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          Authorization: `Bearer ${customerToken}`,
        },
        body: JSON.stringify({
          question: cleanQuestion,
          conversation_id: activeConversationId,
        }),
      });

      if (response.status === 401) {
        clearCustomerSession(
          "Your chat session has expired. Please verify your details to continue."
        );
        return;
      }

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(
          `Chat API returned ${response.status}. ${errorText}`
        );
      }

      const data = await response.json();

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: data.answer,
          sources: data.sources || [],
          selectedAgent: data.selected_agent,
          serviceRequestId: data.service_request_id,
          testDriveRequestId: data.test_drive_request_id,
          complaintId: data.complaint_id,
        },
      ]);
    } catch (err) {
      console.error("Chat API error:", err);

      setError(
        err.message ||
          "Unable to connect to Car Agent AI. Please check the backend and Ollama."
      );

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content:
            "Sorry, I could not process your message. Please check the connection and try again.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    askQuestion(question);
  };

  const uniqueSources = (sources = []) =>
    [
      ...new Map(
        sources.map((source) => [
          `${source.document}-${source.page}`,
          source,
        ])
      ).values(),
    ];

  // Admin Dashboard
  if (showDashboard) {
    return (
      <div className="min-h-screen bg-slate-100">
        <div className="border-b border-slate-200 bg-white px-5 py-3">
          <div className="mx-auto flex max-w-7xl items-center justify-between">
            <p className="font-bold text-slate-900">
              Car Agent <span className="text-blue-700">AI</span>
              <span className="ml-2 text-sm font-normal text-slate-500">
                Admin Panel
              </span>
            </p>

            <button
              type="button"
              onClick={() => setShowDashboard(false)}
              className="rounded-lg bg-blue-700 px-5 py-2 text-sm font-semibold text-white transition hover:bg-blue-800"
            >
              ← Back to Homepage
            </button>
          </div>
        </div>

        <SupportDashboard />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-white text-slate-900">
      {/* Navigation */}
      <header className="sticky top-0 z-50 border-b border-slate-200 bg-white/95 backdrop-blur-lg">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 lg:px-8">
          <a href="#home" className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-700 text-2xl text-white shadow-lg shadow-blue-200">
              🚘
            </div>

            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-900">
                Car Agent <span className="text-blue-700">AI</span>
              </h1>
              <p className="text-xs text-slate-500">
                Intelligent Automotive Assistance
              </p>
            </div>
          </a>

          {/* Desktop Navigation */}
          <nav className="hidden items-center gap-4 text-sm font-medium text-slate-600 md:flex">
            <a href="#home" className="transition hover:text-blue-700">
              Home
            </a>
            <a href="#about" className="transition hover:text-blue-700">
              About
            </a>
            <a href="#capabilities" className="transition hover:text-blue-700">
              Capabilities
            </a>
            <a href="#assistant" className="transition hover:text-blue-700">
              AI Assistant
            </a>

            <button
              type="button"
              onClick={() => setShowDashboard(true)}
              className="whitespace-nowrap rounded-lg border border-blue-700 bg-blue-50 px-4 py-2.5 font-bold text-blue-700 transition hover:bg-blue-700 hover:text-white"
            >
              Admin Dashboard
            </button>

            <button
              type="button"
              onClick={() => scrollTo("assistant")}
              className="whitespace-nowrap rounded-lg bg-blue-700 px-5 py-2.5 font-semibold text-white shadow-md shadow-blue-200 transition hover:bg-blue-800"
            >
              Get Started →
            </button>
          </nav>

          {/* Mobile Menu Button */}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((previous) => !previous)}
            className="rounded-lg border border-slate-200 px-3 py-2 text-xl md:hidden"
            aria-label="Toggle navigation"
            aria-expanded={mobileMenuOpen}
          >
            ☰
          </button>
        </div>

        {/* Mobile Navigation */}
        {mobileMenuOpen && (
          <div className="flex flex-col gap-4 border-t border-slate-200 bg-white px-6 py-5 text-sm font-medium md:hidden">
            <a href="#home" onClick={() => setMobileMenuOpen(false)}>
              Home
            </a>
            <a href="#about" onClick={() => setMobileMenuOpen(false)}>
              About
            </a>
            <a
              href="#capabilities"
              onClick={() => setMobileMenuOpen(false)}
            >
              Capabilities
            </a>
            <a href="#assistant" onClick={() => setMobileMenuOpen(false)}>
              AI Assistant
            </a>

            <button
              type="button"
              onClick={() => {
                setShowDashboard(true);
                setMobileMenuOpen(false);
              }}
              className="rounded-lg bg-blue-50 px-4 py-3 text-left font-bold text-blue-700"
            >
              Admin Dashboard
            </button>

            <button
              type="button"
              onClick={() => scrollTo("assistant")}
              className="rounded-lg bg-blue-700 px-4 py-3 text-white"
            >
              Get Started
            </button>
          </div>
        )}
      </header>

      <main>
        {/* Hero Section */}
        <section id="home" className="relative overflow-hidden bg-slate-50">
          <div className="pointer-events-none absolute -right-40 -top-40 h-96 w-96 rounded-full bg-blue-100/70 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-40 -left-40 h-96 w-96 rounded-full bg-sky-100/70 blur-3xl" />

          <div className="relative mx-auto grid max-w-7xl items-center gap-14 px-5 py-20 sm:py-28 lg:grid-cols-2 lg:px-8">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-white px-4 py-2 text-xs font-semibold text-blue-700 shadow-sm">
                <span className="h-2 w-2 rounded-full bg-green-500" />
                AI-POWERED AUTOMOTIVE ASSISTANCE
              </div>

              <h2 className="mt-7 text-4xl font-extrabold leading-tight tracking-tight text-slate-900 sm:text-5xl lg:text-6xl">
                Your Smart
                <br />
                <span className="text-blue-700">Automotive</span>
                <br />
                Companion.
              </h2>

              <p className="mt-6 max-w-xl text-base leading-8 text-slate-600 sm:text-lg">
                Meet Car Agent AI — your intelligent assistant for vehicle
                discovery, customer support and automotive knowledge.
                Get helpful answers through one simple conversation.
              </p>

              <div className="mt-9 flex flex-wrap gap-4">
                <button
                  type="button"
                  onClick={() => scrollTo("assistant")}
                  className="rounded-xl bg-blue-700 px-7 py-4 text-sm font-bold text-white shadow-xl shadow-blue-200 transition hover:-translate-y-1 hover:bg-blue-800"
                >
                  Chat with AI Assistant →
                </button>

                <button
                  type="button"
                  onClick={() => scrollTo("capabilities")}
                  className="rounded-xl border border-slate-300 bg-white px-7 py-4 text-sm font-bold text-slate-700 transition hover:border-blue-500 hover:text-blue-700"
                >
                  Explore Features
                </button>
              </div>

              <div className="mt-10 flex flex-wrap gap-8 border-t border-slate-200 pt-7">
                <div>
                  <p className="text-xl font-bold text-slate-900">AI</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Powered assistant
                  </p>
                </div>
                <div>
                  <p className="text-xl font-bold text-slate-900">RAG</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Document knowledge
                  </p>
                </div>
                <div>
                  <p className="text-xl font-bold text-slate-900">24/7</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Designed for assistance
                  </p>
                </div>
              </div>
            </div>

            {/* Platform Preview */}
            <div className="relative">
              <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-2xl shadow-slate-200/80 sm:p-8">
                <div className="flex items-center justify-between border-b border-slate-100 pb-5">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-widest text-blue-700">
                      Platform Overview
                    </p>
                    <h3 className="mt-2 text-xl font-bold text-slate-900">
                      Car Agent AI
                    </h3>
                  </div>
                  <div className="rounded-xl bg-blue-50 px-3 py-2 text-2xl">
                    🤖
                  </div>
                </div>

                <div className="mt-6 rounded-2xl bg-slate-50 p-5">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-700 text-xl text-white">
                      ✨
                    </div>
                    <div>
                      <p className="text-sm font-bold text-slate-900">
                        Intelligent Assistance
                      </p>
                      <p className="text-xs text-slate-500">
                        Your automotive AI companion
                      </p>
                    </div>
                  </div>

                  <div className="mt-5 rounded-xl border border-slate-200 bg-white p-4">
                    <p className="text-xs font-semibold text-slate-400">
                      KNOWLEDGE ENGINE
                    </p>
                    <p className="mt-2 text-sm font-semibold text-slate-800">
                      Retrieval Augmented Generation
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      ChromaDB · Sentence Transformers
                    </p>
                  </div>

                  <div className="mt-3 rounded-xl border border-slate-200 bg-white p-4">
                    <p className="text-xs font-semibold text-slate-400">
                      LANGUAGE MODEL
                    </p>
                    <p className="mt-2 text-sm font-semibold text-slate-800">
                      Ollama · Llama 3.2
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Locally running language model
                    </p>
                  </div>
                </div>

                <div className="mt-5 grid grid-cols-3 gap-3">
                  {[
                    ["🚗", "Sales"],
                    ["🔧", "Service"],
                    ["📚", "Knowledge"],
                  ].map(([icon, label]) => (
                    <div
                      key={label}
                      className="rounded-xl border border-slate-200 p-3 text-center"
                    >
                      <p className="text-xl">{icon}</p>
                      <p className="mt-2 text-xs font-semibold text-slate-700">
                        {label}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="absolute -bottom-5 -left-4 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-lg sm:-left-8">
                <p className="text-xs font-semibold text-slate-500">
                  Built with
                </p>
                <p className="mt-1 text-sm font-bold text-blue-700">
                  React + FastAPI
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* About Section */}
        <section
          id="about"
          className="mx-auto max-w-7xl px-5 py-20 lg:px-8"
        >
          <div className="mx-auto max-w-3xl text-center">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-blue-700">
              About The Platform
            </p>
            <h2 className="mt-4 text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl">
              A Smarter Way to Experience Automotive Assistance
            </h2>
            <p className="mt-5 leading-8 text-slate-600">
              Car Agent AI brings together conversational AI and vehicle
              knowledge to help customers find information more easily.
              Ask questions naturally and receive answers grounded in
              the available vehicle documentation.
            </p>
          </div>
        </section>

        {/* Capabilities */}
        <section id="capabilities" className="bg-slate-50 py-20">
          <div className="mx-auto max-w-7xl px-5 lg:px-8">
            <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.2em] text-blue-700">
                  What We Offer
                </p>
                <h2 className="mt-3 text-3xl font-extrabold text-slate-900 sm:text-4xl">
                  Our Core Capabilities
                </h2>
              </div>
              <p className="max-w-md text-sm leading-7 text-slate-500">
                A unified assistant designed to support customers across
                their vehicle discovery and ownership journey.
              </p>
            </div>

            <div className="mt-12 grid gap-6 md:grid-cols-3">
              {CAPABILITIES.map((item) => (
                <article
                  key={item.id}
                  className="group rounded-2xl border border-slate-200 bg-white p-7 shadow-sm transition duration-300 hover:-translate-y-2 hover:border-blue-200 hover:shadow-xl hover:shadow-blue-100/60"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-50 text-3xl transition group-hover:bg-blue-700">
                      <span className="group-hover:scale-110">
                        {item.icon}
                      </span>
                    </div>
                    <span className="text-3xl font-bold text-slate-100">
                      {item.number}
                    </span>
                  </div>

                  <p className="mt-7 text-xs font-bold uppercase tracking-wider text-blue-700">
                    {item.subtitle}
                  </p>
                  <h3 className="mt-2 text-xl font-bold text-slate-900">
                    {item.title}
                  </h3>
                  <p className="mt-4 text-sm leading-7 text-slate-600">
                    {item.description}
                  </p>

                  <ul className="mt-6 space-y-3 border-t border-slate-100 pt-5">
                    {item.features.map((feature) => (
                      <li
                        key={feature}
                        className="flex items-center gap-2 text-sm text-slate-600"
                      >
                        <span className="font-bold text-blue-600">✓</span>
                        {feature}
                      </li>
                    ))}
                  </ul>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* AI Assistant */}
        <section id="assistant" className="px-5 py-20 lg:px-8">
          <div className="mx-auto max-w-5xl">
            <div className="mb-10 text-center">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-blue-700">
                Your Intelligent Companion
              </p>
              <h2 className="mt-3 text-3xl font-extrabold text-slate-900 sm:text-4xl">
                Ask Car Agent AI
              </h2>
              <p className="mx-auto mt-4 max-w-xl text-sm leading-7 text-slate-500">
                Have a question about Tata vehicles? Start a conversation
                with our AI assistant.
              </p>
            </div>

            <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl shadow-slate-200/70">
              {/* Chat Header */}
              <div className="flex items-center justify-between border-b border-slate-100 bg-white px-5 py-5 sm:px-7">
                <div className="flex items-center gap-3">
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-700 text-2xl text-white shadow-lg shadow-blue-200">
                    🤖
                  </div>
                  <div>
                    <h3 className="font-bold text-slate-900">
                      Car Agent AI Assistant
                    </h3>
                    <p className="mt-1 flex items-center gap-2 text-xs text-slate-500">
                      <span className="h-2 w-2 rounded-full bg-green-500" />
                      Powered by RAG & Ollama
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  {customerProfile ? (
                    <div className="flex items-center gap-2">
                      <span className="hidden rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 sm:inline-block">
                        {customerProfile.name}
                      </span>
                      <button
                        type="button"
                        onClick={() => clearCustomerSession()}
                        className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-100"
                      >
                        End Session
                      </button>
                    </div>
                  ) : (
                    <span className="hidden rounded-full bg-blue-50 px-3 py-2 text-xs font-semibold text-blue-700 sm:block">
                      AI CHAT
                    </span>
                  )}
                </div>
              </div>

              {/* Chat Body */}
              <div className="min-h-[400px] max-h-[550px] space-y-5 overflow-y-auto bg-slate-50/70 p-5 sm:p-7">
                {!customerToken ? (
                  <div className="mx-auto flex min-h-[350px] max-w-md flex-col justify-center">
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                      <h3 className="text-lg font-bold text-slate-900">
                        Verify Your Details to Start
                      </h3>
                      <p className="mt-1 text-xs leading-5 text-slate-500">
                        Start a secure session so your chats, service bookings,
                        test drives, and complaints stay linked only to you.
                      </p>

                      {authError && (
                        <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                          {authError}
                        </div>
                      )}

                      {!otpChallengeId ? (
                        <form
                          onSubmit={handleCustomerStart}
                          className="mt-4 space-y-3"
                        >
                          <div>
                            <label className="mb-1 block text-xs font-semibold text-slate-700">
                              Full Name
                            </label>
                            <input
                              type="text"
                              required
                              minLength={2}
                              maxLength={120}
                              value={authName}
                              onChange={(e) => setAuthName(e.target.value)}
                              placeholder="e.g., Aarav Sharma"
                              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500"
                            />
                          </div>

                          <div>
                            <label className="mb-1 block text-xs font-semibold text-slate-700">
                              Mobile Number
                            </label>
                            <input
                              type="tel"
                              required
                              minLength={10}
                              maxLength={20}
                              value={authPhone}
                              onChange={(e) => setAuthPhone(e.target.value)}
                              placeholder="e.g., +919876543210"
                              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500"
                            />
                          </div>

                          <div>
                            <label className="mb-1 block text-xs font-semibold text-slate-700">
                              Email (optional)
                            </label>
                            <input
                              type="email"
                              value={authEmail}
                              onChange={(e) => setAuthEmail(e.target.value)}
                              placeholder="e.g., aarav@example.com"
                              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500"
                            />
                          </div>

                          <button
                            type="submit"
                            disabled={authLoading}
                            className="w-full rounded-xl bg-blue-700 px-4 py-3 text-sm font-bold text-white transition hover:bg-blue-800 disabled:opacity-50"
                          >
                            {authLoading ? "Sending OTP..." : "Send Verification OTP"}
                          </button>
                        </form>
                      ) : (
                        <form
                          onSubmit={handleVerifyOtp}
                          className="mt-4 space-y-3"
                        >
                          <div className="rounded-xl border border-blue-200 bg-blue-50 p-3">
                            <p className="text-sm font-semibold text-blue-900">
                              Verify your mobile number
                            </p>
                            <p className="mt-1 text-xs text-blue-700">
                              Enter the six-digit OTP for {authPhone}.
                            </p>
                            <p className="mt-1 text-xs text-blue-700">
                              OTP validity: {otpExpiresIn} seconds.
                            </p>
                          </div>

                          {developmentOtp && (
                            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3">
                              <p className="text-xs font-semibold text-amber-800">
                                Development OTP
                              </p>
                              <p className="mt-1 text-2xl font-bold tracking-widest text-amber-900">
                                {developmentOtp}
                              </p>
                              <p className="mt-1 text-xs text-amber-700">
                                Testing only. Production OTPs should be delivered privately.
                              </p>
                            </div>
                          )}

                          <div>
                            <label className="mb-1 block text-xs font-semibold text-slate-700">
                              Enter 6-digit OTP
                            </label>
                            <input
                              type="text"
                              inputMode="numeric"
                              autoComplete="one-time-code"
                              required
                              minLength={6}
                              maxLength={6}
                              pattern="[0-9]{6}"
                              value={otpCode}
                              onChange={(e) =>
                                setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))
                              }
                              placeholder="Enter OTP"
                              className="w-full rounded-xl border border-slate-300 px-3 py-3 text-center text-xl font-bold tracking-[0.5em] outline-none focus:border-blue-500"
                            />
                          </div>

                          <button
                            type="submit"
                            disabled={authLoading || otpCode.length !== 6}
                            className="w-full rounded-xl bg-blue-700 px-4 py-3 text-sm font-bold text-white transition hover:bg-blue-800 disabled:opacity-50"
                          >
                            {authLoading ? "Verifying..." : "Verify OTP and Start Chat"}
                          </button>

                          <button
                            type="button"
                            disabled={authLoading}
                            onClick={() => {
                              setOtpChallengeId("");
                              setOtpCode("");
                              setDevelopmentOtp("");
                              setAuthError("");
                            }}
                            className="w-full rounded-xl border border-slate-300 px-4 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
                          >
                            Change Details
                          </button>
                        </form>
                      )}
                    </div>
                  </div>
                ) : (
                  <>
                {messages.length === 0 && (
                  <div className="flex min-h-[350px] flex-col items-center justify-center text-center">
                    <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-blue-50 text-4xl">
                      💬
                    </div>

                    <h3 className="mt-5 text-xl font-bold text-slate-900">
                      Hello! How can I help you?
                    </h3>
                    <p className="mt-2 max-w-sm text-sm leading-6 text-slate-500">
                      Ask me about vehicle specifications, service appointments,
                      engine details and more.
                    </p>

                    <div className="mt-7 flex w-full max-w-xl flex-col gap-3">
                      {SUGGESTIONS.map((suggestion) => (
                        <button
                          key={suggestion}
                          type="button"
                          onClick={() => askQuestion(suggestion)}
                          disabled={loading}
                          className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-left text-sm text-slate-700 shadow-sm transition hover:border-blue-300 hover:bg-blue-50 hover:text-blue-800 disabled:opacity-50"
                        >
                          <span className="mr-2 text-blue-600">✦</span>
                          {suggestion}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {messages.map((message, index) => (
                  <div
                    key={index}
                    className={`flex ${
                      message.role === "user"
                        ? "justify-end"
                        : "justify-start"
                    }`}
                  >
                    <div
                      className={`max-w-[90%] rounded-2xl p-4 sm:max-w-[85%] ${
                        message.role === "user"
                          ? "rounded-br-sm bg-blue-700 text-white shadow-md shadow-blue-100"
                          : "rounded-bl-sm border border-slate-200 bg-white text-slate-800 shadow-sm"
                      }`}
                    >
                      <p
                        className={`mb-2 text-xs font-bold ${
                          message.role === "user"
                            ? "text-blue-100"
                            : "text-blue-700"
                        }`}
                      >
                        {message.role === "user" ? "You" : "Car Agent AI"}
                      </p>

                      <p className="whitespace-pre-wrap text-sm leading-7">
                        {message.content}
                      </p>

                      {message.selectedAgent && (
                        <p className="mt-3 text-xs text-slate-400">
                          Handled by: {message.selectedAgent} agent
                        </p>
                      )}

                      {/* Service Request Confirmation */}
                      {message.serviceRequestId && (
                        <div className="mt-4 rounded-xl border border-green-200 bg-green-50 p-3">
                          <p className="text-sm font-bold text-green-800">
                            Service request submitted successfully!
                          </p>
                          <p className="mt-1 text-sm text-green-700">
                            Request ID: {message.serviceRequestId}
                          </p>
                          <p className="mt-1 text-xs text-green-700">
                            The service centre must confirm the appointment.
                          </p>
                        </div>
                      )}

                      {/* Test Drive Confirmation */}
                      {message.testDriveRequestId && (
                        <div className="mt-4 rounded-xl border border-blue-200 bg-blue-50 p-3">
                          <p className="text-sm font-bold text-blue-800">
                            Test-drive request submitted successfully!
                          </p>
                          <p className="mt-1 text-sm text-blue-700">
                            Request ID: {message.testDriveRequestId}
                          </p>
                          <p className="mt-1 text-xs text-blue-700">
                            The showroom must confirm the test drive.
                          </p>
                        </div>
                      )}

                      {/* Complaint Confirmation */}
                      {message.complaintId && (
                        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
                          <div className="flex items-center gap-2">
                            <span className="text-xl">📋</span>
                            <p className="text-sm font-bold text-amber-900">
                              Complaint registered successfully!
                            </p>
                          </div>

                          <div className="mt-3 rounded-lg border border-amber-200 bg-white p-3">
                            <p className="text-xs font-medium text-slate-500">
                              COMPLAINT ID
                            </p>
                            <p className="mt-1 text-xl font-bold text-slate-900">
                              #{message.complaintId}
                            </p>

                            <div className="mt-3 flex items-center justify-between">
                              <span className="text-sm text-slate-600">
                                Current status
                              </span>
                              <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-800">
                                Open
                              </span>
                            </div>
                          </div>

                          <p className="mt-3 text-xs leading-5 text-amber-800">
                            Your complaint has been submitted. The support team
                            will review it and contact you. Registration does
                            not mean that the issue has already been resolved.
                          </p>
                        </div>
                      )}

                      {/* RAG Sources */}
                      {message.sources?.length > 0 && (
                        <div className="mt-4 border-t border-slate-200 pt-3">
                          <p className="mb-2 text-xs font-bold text-blue-700">
                            📄 Information Sources
                          </p>
                          {uniqueSources(message.sources).map((source, i) => (
                            <p key={i} className="mt-1 text-xs text-slate-500">
                              {source.document} — Page {source.page}
                            </p>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ))}

                {loading && (
                  <div className="flex justify-start">
                    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                      <p className="text-sm font-medium text-slate-700">
                        Car Agent AI is preparing your answer...
                      </p>
                      <div className="mt-3 flex gap-1.5">
                        {[0, 1, 2].map((dot) => (
                          <span
                            key={dot}
                            className="h-2.5 w-2.5 animate-bounce rounded-full bg-blue-600"
                            style={{ animationDelay: `${dot * 150}ms` }}
                          />
                        ))}
                      </div>
                    </div>
                  </div>
                )}
                  </>
                )}
              </div>

              {/* Error */}
              {error && (
                <div className="mx-5 mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  {error}
                </div>
              )}

              {/* Chat Input */}
              {customerToken && (
              <form
                onSubmit={handleSubmit}
                className="border-t border-slate-100 bg-white p-4 sm:p-6"
              >
                <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 p-2 transition focus-within:border-blue-500 focus-within:ring-4 focus-within:ring-blue-50">
                  <input
                    type="text"
                    value={question}
                    onChange={(event) => setQuestion(event.target.value)}
                    placeholder="Ask anything about Tata vehicles..."
                    maxLength={2000}
                    disabled={loading}
                    className="min-w-0 flex-1 bg-transparent px-3 py-3 text-sm text-slate-900 outline-none placeholder:text-slate-400"
                  />

                  <button
                    type="submit"
                    disabled={!question.trim() || loading}
                    className="rounded-xl bg-blue-700 px-5 py-3 text-sm font-bold text-white shadow-md transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Send ↑
                  </button>
                </div>

                <p className="mt-3 text-center text-xs text-slate-400">
                  AI-generated responses are based on available vehicle documents.
                </p>

                {conversationId && (
                  <p className="mt-2 text-center text-xs text-slate-400">
                    Conversation connected · ID: {conversationId}
                  </p>
                )}
              </form>
              )}
            </div>
          </div>
        </section>

        {/* Call to Action */}
        <section className="bg-blue-700 px-5 py-16 text-center text-white">
          <div className="mx-auto max-w-3xl">
            <h2 className="text-3xl font-extrabold sm:text-4xl">
              Ready to Explore Smarter Assistance?
            </h2>
            <p className="mt-4 text-sm leading-7 text-blue-100">
              Start a conversation with Car Agent AI and discover a smarter
              way to access automotive information.
            </p>
            <button
              type="button"
              onClick={() => scrollTo("assistant")}
              className="mt-7 rounded-xl bg-white px-7 py-3.5 text-sm font-bold text-blue-700 shadow-lg transition hover:bg-blue-50"
            >
              Start a Conversation →
            </button>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-3 px-5 py-7 text-center sm:flex-row sm:text-left lg:px-8">
          <div>
            <p className="font-bold text-slate-900">
              Car Agent <span className="text-blue-700">AI</span>
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Intelligent Automotive Customer Assistance Platform
            </p>
          </div>

          <p className="text-xs text-slate-400">
            Built with React · FastAPI · ChromaDB · Ollama
          </p>
        </div>
      </footer>
    </div>
  );
}
