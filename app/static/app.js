const { useState, useEffect, useCallback, useRef } = React;

// --- API Client Helpers ---
async function apiFetch(url, options = {}) {
  const defaultHeaders = {
    'Accept': 'application/json',
    'Content-Type': 'application/json',
  };
  const response = await fetch(url, {
    ...options,
    headers: { ...defaultHeaders, ...options.headers },
  });
  if (response.status === 401) {
    throw new Error('UNAUTHORIZED');
  }
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch (e) {
    data = text;
  }
  if (!response.ok) {
    const detail = data && (data.detail ?? data.error);
    const errorMsg = Array.isArray(detail)
      ? detail.map((item) => {
          const location = Array.isArray(item.loc) ? item.loc.join('.') : '';
          return `${location ? `${location}: ` : ''}${item.msg || item.message || JSON.stringify(item)}`;
        }).join('; ')
      : (detail && typeof detail === 'object'
        ? (detail.message || JSON.stringify(detail))
        : (detail || `HTTP ${response.status}`));
    throw new Error(errorMsg);
  }
  return data;
}

// --- Main Application Component ---
function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('dashboard');
  const [selectedRunId, setSelectedRunId] = useState(null);
  const [notification, setNotification] = useState(null);
  const [brokerStatus, setBrokerStatus] = useState(null);

  const showNotification = (message, type = 'info') => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 5000);
  };

  // Check current session
  const checkAuth = async () => {
    try {
      const u = await apiFetch('/api/auth/me');
      setUser(u);
      loadBrokerStatus();
    } catch (err) {
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  const loadBrokerStatus = async () => {
    try {
      const bs = await apiFetch('/api/broker/status');
      setBrokerStatus(bs);
    } catch (err) {
      console.error('Failed to load broker status:', err);
    }
  };

  useEffect(() => {
    // Check URL parameters for OAuth callbacks
    const params = new URLSearchParams(window.location.search);
    if (params.get('broker_connected')) {
      showNotification('Successfully authorized with Zerodha! Kite session is active.', 'success');
      window.history.replaceState({}, document.title, window.location.pathname);
    } else if (params.get('broker_error')) {
      showNotification(`Broker authorization failed: ${params.get('broker_error')}`, 'error');
      window.history.replaceState({}, document.title, window.location.pathname);
    }
    checkAuth();
  }, []);

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-950 text-slate-400">
        <div className="flex flex-col items-center gap-3">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-blue-500 border-t-transparent"></div>
          <span className="text-sm font-medium">Initializing TradingBot Engine...</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onLoginSuccess={checkAuth} showNotification={showNotification} />;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Navigation */}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center gap-8">
            <div className="flex items-center gap-2 cursor-pointer" onClick={() => setActiveTab('dashboard')}>
              <div className="h-9 w-9 rounded-lg bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center font-bold text-lg shadow-lg shadow-blue-500/20">
                ⚡
              </div>
              <div>
                <span className="font-bold text-base tracking-tight text-white">TradingBot</span>
                <span className="ml-1 text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded bg-blue-950 text-blue-400 border border-blue-800/60">Positional</span>
              </div>
            </div>

            <nav className="hidden md:flex items-center gap-1 text-sm font-medium">
              <button
                onClick={() => { setActiveTab('dashboard'); setSelectedRunId(null); }}
                className={`px-3 py-1.5 rounded-md transition ${activeTab === 'dashboard' ? 'bg-slate-800 text-white font-semibold' : 'text-slate-400 hover:text-slate-200'}`}
              >
                Dashboard
              </button>
              <button
                onClick={() => { setActiveTab('broker'); setSelectedRunId(null); }}
                className={`px-3 py-1.5 rounded-md transition flex items-center gap-1.5 ${activeTab === 'broker' ? 'bg-slate-800 text-white font-semibold' : 'text-slate-400 hover:text-slate-200'}`}
              >
                Broker
                {brokerStatus && (
                  <span className={`h-2 w-2 rounded-full ${brokerStatus.ready_to_trade ? 'bg-emerald-500' : 'bg-amber-500'}`}></span>
                )}
              </button>
              <button
                onClick={() => { setActiveTab('templates'); setSelectedRunId(null); }}
                className={`px-3 py-1.5 rounded-md transition ${activeTab === 'templates' ? 'bg-slate-800 text-white font-semibold' : 'text-slate-400 hover:text-slate-200'}`}
              >
                Templates
              </button>
              <button
                onClick={() => { setActiveTab('runs'); setSelectedRunId(null); }}
                className={`px-3 py-1.5 rounded-md transition ${activeTab === 'runs' || activeTab === 'run_detail' ? 'bg-slate-800 text-white font-semibold' : 'text-slate-400 hover:text-slate-200'}`}
              >
                Strategy Runs
              </button>
            </nav>
          </div>

          <div className="flex items-center gap-4">
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-400 border border-slate-800 px-3 py-1 rounded-full bg-slate-900">
              <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse"></span>
              <span>{user.email}</span>
            </div>
            <button
              onClick={async () => {
                await apiFetch('/api/auth/logout', { method: 'POST' });
                setUser(null);
              }}
              className="text-xs text-slate-400 hover:text-rose-400 transition font-medium border border-slate-800 hover:border-rose-900/50 px-3 py-1.5 rounded-md bg-slate-900"
            >
              Sign Out
            </button>
          </div>
        </div>
      </header>

      {/* Global Notification Banner */}
      {notification && (
        <div className={`py-2 px-4 text-center text-sm font-medium border-b ${
          notification.type === 'success' ? 'bg-emerald-950/80 border-emerald-800 text-emerald-200' :
          notification.type === 'error' ? 'bg-rose-950/80 border-rose-800 text-rose-200' :
          'bg-blue-950/80 border-blue-800 text-blue-200'
        }`}>
          {notification.message}
        </div>
      )}

      {/* Main Content Viewport */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {activeTab === 'dashboard' && (
          <DashboardView
            user={user}
            brokerStatus={brokerStatus}
            onNavigate={(tab, runId = null) => {
              setActiveTab(tab);
              if (runId) setSelectedRunId(runId);
            }}
            showNotification={showNotification}
          />
        )}
        {activeTab === 'broker' && (
          <BrokerView
            brokerStatus={brokerStatus}
            onReloadStatus={loadBrokerStatus}
            showNotification={showNotification}
          />
        )}
        {activeTab === 'templates' && (
          <TemplatesView
            brokerStatus={brokerStatus}
            onDeployRun={(runId) => {
              setSelectedRunId(runId);
              setActiveTab('run_detail');
            }}
            showNotification={showNotification}
          />
        )}
        {activeTab === 'runs' && (
          <RunsView
            onSelectRun={(runId) => {
              setSelectedRunId(runId);
              setActiveTab('run_detail');
            }}
            showNotification={showNotification}
          />
        )}
        {activeTab === 'run_detail' && (
          <RunDetailView
            runId={selectedRunId}
            onBack={() => setActiveTab('runs')}
            showNotification={showNotification}
          />
        )}
      </main>
    </div>
  );
}

// --- Auth Screen Component ---
function AuthScreen({ onLoginSuccess, showNotification }) {
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const endpoint = isRegister ? '/api/auth/register' : '/api/auth/login';
      await apiFetch(endpoint, {
        method: 'POST',
        body: JSON.stringify({ email: email.trim(), password }),
      });
      if (isRegister) {
        showNotification('Registration successful! Please login with your credentials.', 'success');
        setIsRegister(false);
      } else {
        onLoginSuccess();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 p-4">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-xl p-8 shadow-2xl">
        <div className="text-center mb-6">
          <div className="inline-flex h-12 w-12 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-500 items-center justify-center text-2xl mb-3 shadow-lg shadow-blue-500/20">
            ⚡
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            {isRegister ? 'Create Trading Account' : 'Welcome to TradingBot'}
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            NIFTY Positional Short Strangle Autonomous System
          </p>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-rose-950/60 border border-rose-800/80 rounded-lg text-rose-300 text-xs font-medium">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
              Email Address
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="operator@tradingbot.local"
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2 text-sm text-white focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
              Password
            </label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2 text-sm text-white focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full mt-2 bg-blue-600 hover:bg-blue-500 active:bg-blue-700 text-white font-semibold py-2.5 rounded-lg text-sm transition shadow-lg shadow-blue-600/25 disabled:opacity-50"
          >
            {loading ? 'Processing...' : (isRegister ? 'Register Account' : 'Sign In')}
          </button>
        </form>

        <div className="mt-6 text-center text-xs text-slate-400">
          {isRegister ? 'Already have an account?' : "Don't have an account yet?"}{' '}
          <button
            onClick={() => { setIsRegister(!isRegister); setError(null); }}
            className="text-blue-400 hover:text-blue-300 font-semibold underline underline-offset-2 ml-1"
          >
            {isRegister ? 'Sign In' : 'Create One'}
          </button>
        </div>
      </div>
    </div>
  );
}

// --- Dashboard View Component ---
function DashboardView({ user, brokerStatus, onNavigate, showNotification }) {
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadDashboard();
  }, []);

  const loadDashboard = async () => {
    try {
      const data = await apiFetch('/api/strategy-runs');
      setRuns(data || []);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const activeRuns = runs.filter((r) => r.status === 'ACTIVE');
  const paperRuns = runs.filter((r) => r.mode === 'PAPER');
  const liveRuns = runs.filter((r) => r.mode === 'LIVE');

  return (
    <div className="space-y-6">
      {/* Top Welcome & Health */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-slate-900 border border-slate-800 p-6 rounded-xl">
        <div>
          <h2 className="text-xl font-bold text-white">Engine Dashboard</h2>
          <p className="text-sm text-slate-400 mt-1">
            Real-time positional risk monitoring & automated execution state
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => onNavigate('templates')}
            className="bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold px-4 py-2 rounded-lg transition shadow-md shadow-blue-600/20"
          >
            + New Strategy Run
          </button>
          <button
            onClick={() => onNavigate('broker')}
            className="border border-slate-700 hover:border-slate-600 text-slate-200 text-xs font-semibold px-4 py-2 rounded-lg transition bg-slate-800"
          >
            Broker Settings
          </button>
        </div>
      </div>

      {/* Metric Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900 border border-slate-800 p-5 rounded-xl">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Active Runs</div>
          <div className="text-2xl font-bold text-white mt-2 flex items-baseline gap-2">
            <span>{activeRuns.length}</span>
            <span className="text-xs text-slate-500 font-normal">/ {runs.length} total</span>
          </div>
          <div className="text-[11px] text-emerald-400 mt-1 flex items-center gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400"></span>
            Streaming live ticks
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 p-5 rounded-xl">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Broker Readiness</div>
          <div className="text-base font-bold mt-2">
            {brokerStatus?.ready_to_trade ? (
              <span className="text-emerald-400 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-emerald-400"></span>
                Connected & Ready
              </span>
            ) : (
              <span className="text-amber-400 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-amber-400"></span>
                {brokerStatus?.broker_user_id ? 'Authorization Needed' : 'Not Configured'}
              </span>
            )}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Zerodha Kite API v3
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 p-5 rounded-xl">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Paper vs Live</div>
          <div className="text-2xl font-bold text-white mt-2 flex items-baseline gap-3">
            <span className="text-blue-400">{paperRuns.length} <span className="text-xs font-normal text-slate-400">Paper</span></span>
            <span className="text-purple-400">{liveRuns.length} <span className="text-xs font-normal text-slate-400">Live</span></span>
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Sub-millisecond simulated fill engine
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 p-5 rounded-xl">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Combined Target Rule</div>
          <div className="text-2xl font-bold text-emerald-400 mt-2">
            50.0 <span className="text-xs font-normal text-slate-400">pts decay</span>
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Lock 80% gain at 40-pt trail floor
          </div>
        </div>
      </div>

      {/* Active Runs Table */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="p-5 border-b border-slate-800 flex items-center justify-between">
          <h3 className="font-semibold text-white text-sm">Active & Recent Strategy Runs</h3>
          <button
            onClick={() => onNavigate('runs')}
            className="text-xs text-blue-400 hover:text-blue-300 font-medium"
          >
            View All Runs &rarr;
          </button>
        </div>

        {runs.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-sm">
            No strategy runs found. Deploy a template to launch your first short strangle.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/60 text-slate-400 uppercase tracking-wider border-b border-slate-800">
                <tr>
                  <th className="py-3 px-4">Run ID</th>
                  <th className="py-3 px-4">Strategy</th>
                  <th className="py-3 px-4">Mode</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Created</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {runs.slice(0, 5).map((run) => (
                  <tr key={run.id} className="hover:bg-slate-800/40 transition">
                    <td className="py-3 px-4 font-mono font-medium text-slate-200">
                      {run.id.substring(0, 8)}...
                    </td>
                    <td className="py-3 px-4 text-slate-300">{run.strategy_code}</td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${run.mode === 'LIVE' ? 'bg-purple-950 text-purple-400 border border-purple-800/50' : 'bg-blue-950 text-blue-400 border border-blue-800/50'}`}>
                        {run.mode}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        run.status === 'ACTIVE' ? 'bg-emerald-950 text-emerald-400 border border-emerald-800/50' :
                        run.status === 'DRAFT' ? 'bg-amber-950 text-amber-400 border border-amber-800/50' :
                        'bg-slate-800 text-slate-400 border border-slate-700'
                      }`}>
                        {run.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-slate-400">
                      {new Date(run.created_at).toLocaleDateString()} {new Date(run.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => onNavigate('run_detail', run.id)}
                        className="bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold px-2.5 py-1 rounded text-[11px] transition"
                      >
                        Monitor
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

// --- Broker Settings View ---
function BrokerView({ brokerStatus, onReloadStatus, showNotification }) {
  const [clientId, setClientId] = useState(brokerStatus?.broker_user_id || '');
  const [apiKey, setApiKey] = useState('');
  const [apiSecret, setApiSecret] = useState('');
  const [saving, setSaving] = useState(false);
  const [authorizing, setAuthorizing] = useState(false);

  const redirectUrl = `${window.location.origin}/broker/callback`;

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch('/api/broker/credentials', {
        method: 'POST',
        body: JSON.stringify({
          broker_user_id: clientId.trim(),
          api_key: apiKey.trim(),
          api_secret: apiSecret.trim(),
        }),
      });
      showNotification('Broker credentials saved & encrypted securely in database.', 'success');
      onReloadStatus();
      setApiKey('');
      setApiSecret('');
    } catch (err) {
      showNotification(`Failed to save credentials: ${err.message}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleAuthorize = async () => {
    setAuthorizing(true);
    try {
      const data = await apiFetch('/api/broker/login-url');
      if (data.login_url) {
        window.location.href = data.login_url;
      }
    } catch (err) {
      showNotification(`Failed to generate Zerodha login URL: ${err.message}`, 'error');
      setAuthorizing(false);
    }
  };

  const handleDisconnect = async () => {
    try {
      await apiFetch('/api/broker/disconnect', { method: 'POST' });
      showNotification('Broker session disconnected.', 'info');
      onReloadStatus();
    } catch (err) {
      showNotification(`Failed to disconnect: ${err.message}`, 'error');
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      {/* Title */}
      <div>
        <h2 className="text-xl font-bold text-white">Zerodha Kite Connect Setup</h2>
        <p className="text-sm text-slate-400 mt-1">
          Configure API credentials and authenticate your daily trading session with Zerodha.
        </p>
      </div>

      {/* Status Box */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-slate-900 border border-slate-800 p-4 rounded-xl">
          <div className="text-xs font-semibold text-slate-400 uppercase">Token Status</div>
          <div className="mt-2">
            <span className={`px-2.5 py-1 rounded text-xs font-bold ${brokerStatus?.token_status === 'VALID' ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' : 'bg-rose-950 text-rose-400 border border-rose-800'}`}>
              {brokerStatus?.token_status || 'NOT CONFIGURED'}
            </span>
          </div>
          {brokerStatus?.token_expires_at && (
            <div className="text-[11px] text-slate-500 mt-2">
              Valid until: {new Date(brokerStatus.token_expires_at).toLocaleString()}
            </div>
          )}
        </div>

        <div className="bg-slate-900 border border-slate-800 p-4 rounded-xl">
          <div className="text-xs font-semibold text-slate-400 uppercase">Trading Readiness</div>
          <div className="mt-2">
            <span className={`px-2.5 py-1 rounded text-xs font-bold ${brokerStatus?.ready_to_trade ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' : 'bg-amber-950 text-amber-400 border border-amber-800'}`}>
              {brokerStatus?.ready_to_trade ? 'READY FOR LIVE TRADING' : 'AUTHORIZATION REQUIRED'}
            </span>
          </div>
          <div className="text-[11px] text-slate-500 mt-2">
            Status: {brokerStatus?.broker_status || 'UNAVAILABLE'}
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 p-4 rounded-xl flex flex-col justify-between">
          <div className="text-xs font-semibold text-slate-400 uppercase">OAuth Authentication</div>
          <div className="flex gap-2 mt-2">
            <button
              onClick={handleAuthorize}
              disabled={authorizing || !brokerStatus?.broker_user_id}
              className="flex-1 bg-emerald-600 hover:bg-emerald-500 active:bg-emerald-700 text-white font-semibold py-2 px-3 rounded-lg text-xs transition shadow-md shadow-emerald-600/20 disabled:opacity-40"
            >
              {authorizing ? 'Redirecting...' : 'Authorize Zerodha'}
            </button>
            {brokerStatus?.ready_to_trade && (
              <button
                onClick={handleDisconnect}
                className="bg-slate-800 hover:bg-rose-950 hover:text-rose-400 text-slate-300 font-semibold py-2 px-3 rounded-lg text-xs transition border border-slate-700"
              >
                Disconnect
              </button>
            )}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Single-sign-on daily authorization
          </div>
        </div>
      </div>

      {/* Redirect URL Configuration Box */}
      <div className="bg-slate-900/60 border border-blue-900/40 p-5 rounded-xl">
        <h4 className="text-sm font-semibold text-blue-300 flex items-center gap-2">
          <span>ℹ️</span> Zerodha Developer App Redirect URL
        </h4>
        <p className="text-xs text-slate-400 mt-1 leading-relaxed">
          In your <a href="https://developers.kite.trade" target="_blank" className="text-blue-400 underline underline-offset-2">Zerodha Kite Developer App Settings</a>, configure your <strong>Redirect URL</strong> exactly as:
        </p>
        <div className="flex items-center gap-2 mt-3">
          <input
            type="text"
            readOnly
            value={redirectUrl}
            className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs font-mono text-emerald-400 select-all"
          />
          <button
            type="button"
            onClick={() => {
              navigator.clipboard.writeText(redirectUrl);
              showNotification('Redirect URL copied to clipboard!', 'success');
            }}
            className="bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold px-3 py-2 rounded-lg transition border border-slate-700"
          >
            Copy URL
          </button>
        </div>
      </div>

      {/* Credential Form Card */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6">
        <h3 className="text-base font-semibold text-white mb-4">API Key & Secret Setup</h3>
        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
              Zerodha Client ID
            </label>
            <input
              type="text"
              required
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              placeholder="e.g. AB1234"
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2 text-sm text-white focus:outline-none focus:border-blue-500"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Kite Connect API Key
              </label>
              <input
                type="text"
                required
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="Enter API Key"
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2 text-sm text-white focus:outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Kite Connect API Secret
              </label>
              <input
                type="password"
                required
                value={apiSecret}
                onChange={(e) => setApiSecret(e.target.value)}
                placeholder="••••••••••••••••"
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2 text-sm text-white focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={saving}
              className="bg-blue-600 hover:bg-blue-500 active:bg-blue-700 text-white font-semibold py-2.5 px-6 rounded-lg text-sm transition shadow-lg shadow-blue-600/20 disabled:opacity-50"
            >
              {saving ? 'Encrypting & Saving...' : 'Save & Encrypt Credentials'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// --- Templates View Component ---
// --- Strategy Templates View Component ---
function TemplatesView({ brokerStatus, onDeployRun, showNotification }) {
  const [templates, setTemplates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingTemplate, setEditingTemplate] = useState(null);

  const initialFormData = {
    name: 'NIFTY Positional Short Strangle (50-pt Target)',
    strategy_code: 'NIFTY_POSITIONAL_STRANGLE',
    underlying: 'NIFTY',
    expiry_rule: 'FOLLOWING_TUESDAY',
    selected_expiry_date: '',
    entry_day: 'WEDNESDAY',
    entry_time: '09:30',
    position_quantity: 50,
    strike_window_size: 40,
    target_points: 50.0,
    overall_stop_loss_points: 25.0,
    trailing_activation_percentage: 80.0,
    trailing_activation_points: 40.0,
    trailing_lock_percentage: 80.0,
    individual_leg_stop_loss_percentage: 50.0,
    imbalance_threshold: 40.0,
    maximum_rebalances: 5,
    order_retry_count: 3,
    strike_selection_mode: 'AUTO',
    short_ce_strike: '',
    short_pe_strike: '',
    short_ce_strike: '25200',
    short_pe_strike: '24800',
    short_ce_instrument: '',
    short_pe_instrument: '',
    ce_hedge_strike: '',
    pe_hedge_strike: '',
    ce_hedge_strike: '25600',
    pe_hedge_strike: '24400',
    ce_hedge_instrument: '',
    pe_hedge_instrument: '',
    ce_hedge_quantity: 50,
    pe_hedge_quantity: 50,
    live_or_paper_mode: 'PAPER',
  };

  const [formData, setFormData] = useState(initialFormData);
  const [templateError, setTemplateError] = useState(null);

  const loadTemplates = async () => {
    try {
      const data = await apiFetch('/api/strategy-configurations');
      setTemplates(data || []);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTemplates();
  }, []);

  const handleTargetChange = (val) => {
    const t = parseFloat(val);
    const pct = parseFloat(formData.trailing_activation_percentage) || 80.0;
    const computedActivation = !isNaN(t) ? Number((t * (pct / 100)).toFixed(1)) : formData.trailing_activation_points;
    setFormData((prev) => ({
      ...prev,
      target_points: val,
      trailing_activation_points: computedActivation,
    }));
  };

  const handleTrailingPctChange = (val) => {
    const pct = parseFloat(val);
    const t = parseFloat(formData.target_points) || 0.0;
    const computedActivation = !isNaN(pct) ? Number((t * (pct / 100)).toFixed(1)) : formData.trailing_activation_points;
    setFormData((prev) => ({
      ...prev,
      trailing_activation_percentage: val,
      trailing_activation_points: computedActivation,
    }));
  };

  const handleOpenCreateModal = () => {
    setTemplateError(null);
    setEditingTemplate(null);
    setFormData(initialFormData);
    setIsModalOpen(true);
  };

  const handleOpenEditModal = (tpl) => {
    setTemplateError(null);
    setEditingTemplate(tpl);
    const p = tpl.parameters || {};
    setFormData({
      name: tpl.name,
      strategy_code: tpl.strategy_code,
      underlying: p.underlying || 'NIFTY',
      expiry_rule: p.expiry_rule || 'FOLLOWING_TUESDAY',
      selected_expiry_date: p.selected_expiry_date || '',
      entry_day: p.entry_day || 'WEDNESDAY',
      entry_time: p.entry_time || '09:30',
      position_quantity: p.position_quantity ?? 50,
      strike_window_size: p.strike_window_size ?? 40,
      target_points: p.target_points ?? 50.0,
      overall_stop_loss_points: p.overall_stop_loss_points ?? 25.0,
      trailing_activation_percentage: p.trailing_activation_percentage ?? 80.0,
      trailing_activation_points: p.trailing_activation_points ?? 40.0,
      trailing_lock_percentage: p.trailing_lock_percentage ?? 80.0,
      individual_leg_stop_loss_percentage: p.individual_leg_stop_loss_percentage ?? 50.0,
      imbalance_threshold: p.imbalance_threshold ?? 40.0,
      maximum_rebalances: p.maximum_rebalances ?? 5,
      order_retry_count: p.order_retry_count ?? 3,
      strike_selection_mode: p.strike_selection_mode || 'AUTO',
      short_ce_strike: p.short_ce_strike != null ? String(p.short_ce_strike) : '',
      short_pe_strike: p.short_pe_strike != null ? String(p.short_pe_strike) : '',
      short_ce_strike: p.short_ce_strike != null ? String(p.short_ce_strike) : '25200',
      short_pe_strike: p.short_pe_strike != null ? String(p.short_pe_strike) : '24800',
      short_ce_instrument: p.short_ce_instrument || '',
      short_pe_instrument: p.short_pe_instrument || '',
      ce_hedge_strike: p.ce_hedge_strike != null ? String(p.ce_hedge_strike) : '',
      pe_hedge_strike: p.pe_hedge_strike != null ? String(p.pe_hedge_strike) : '',
      ce_hedge_strike: p.ce_hedge_strike != null ? String(p.ce_hedge_strike) : '25600',
      pe_hedge_strike: p.pe_hedge_strike != null ? String(p.pe_hedge_strike) : '24400',
      ce_hedge_instrument: p.ce_hedge_instrument || '',
      pe_hedge_instrument: p.pe_hedge_instrument || '',
      ce_hedge_quantity: p.ce_hedge_quantity ?? 50,
      pe_hedge_quantity: p.pe_hedge_quantity ?? 50,
      live_or_paper_mode: p.live_or_paper_mode || 'PAPER',
    });
    setIsModalOpen(true);
  };

  const handleCreateOrUpdate = async (e) => {
    e.preventDefault();
    setTemplateError(null);
    try {
      const shortCe = Number(formData.short_ce_strike);
      const shortPe = Number(formData.short_pe_strike);
      const hedgeCe = Number(formData.ce_hedge_strike);
      const hedgePe = Number(formData.pe_hedge_strike);
      const posQty = Number(formData.position_quantity);
      const hedgeCeQty = Number(formData.ce_hedge_quantity);
      const hedgePeQty = Number(formData.pe_hedge_quantity);

      if (!shortCe || !shortPe || !hedgeCe || !hedgePe) {
        const message = 'All 4 strikes (Short CE, Short PE, CE Hedge, PE Hedge) are strictly required.';
        setTemplateError(message);
        showNotification(message, 'error');
        return;
      }
      if (shortCe <= shortPe) {
        const message = `Short CE strike (${shortCe}) must be strictly greater than Short PE strike (${shortPe}).`;
        setTemplateError(message);
        showNotification(message, 'error');
        return;
      }
      if (hedgeCe <= shortCe) {
        const message = `CE Hedge strike (${hedgeCe}) must be further OTM (strictly greater than) Short CE strike (${shortCe}).`;
        setTemplateError(message);
        showNotification(message, 'error');
        return;
      }
      if (hedgePe >= shortPe) {
        const message = `PE Hedge strike (${hedgePe}) must be further OTM (strictly less than) Short PE strike (${shortPe}).`;
        setTemplateError(message);
        showNotification(message, 'error');
        return;
      }
      if (hedgeCeQty < posQty || hedgePeQty < posQty) {
        const message = 'Hedge quantities must be greater than or equal to short position quantity.';
        setTemplateError(message);
        showNotification(message, 'error');
        return;
      }

      const payload = {
        name: formData.name,
        strategy_code: formData.strategy_code,
        parameters: {
          underlying: formData.underlying || 'NIFTY',
          expiry_rule: formData.expiry_rule || 'FOLLOWING_TUESDAY',
          selected_expiry_date: formData.selected_expiry_date ? formData.selected_expiry_date.trim() : null,
          entry_day: formData.entry_day || 'WEDNESDAY',
          entry_time: formData.entry_time || '09:30',
          position_quantity: Number(formData.position_quantity),
          position_quantity: posQty,
          strike_window_size: Number(formData.strike_window_size),
          target_points: Number(formData.target_points),
          overall_stop_loss_points: Number(formData.overall_stop_loss_points),
          trailing_activation_percentage: Number(formData.trailing_activation_percentage || 80.0),
          trailing_activation_points: Number(formData.trailing_activation_points),
          trailing_lock_percentage: Number(formData.trailing_lock_percentage),
          individual_leg_stop_loss_percentage: Number(formData.individual_leg_stop_loss_percentage),
          imbalance_threshold: Number(formData.imbalance_threshold),
          maximum_rebalances: Number(formData.maximum_rebalances),
          order_retry_count: Number(formData.order_retry_count),
          strike_selection_mode: formData.strike_selection_mode || 'AUTO',
          short_ce_strike: formData.short_ce_strike !== '' ? Number(formData.short_ce_strike) : null,
          short_pe_strike: formData.short_pe_strike !== '' ? Number(formData.short_pe_strike) : null,
          short_ce_strike: shortCe,
          short_pe_strike: shortPe,
          short_ce_instrument: formData.short_ce_instrument ? formData.short_ce_instrument.trim() : null,
          short_pe_instrument: formData.short_pe_instrument ? formData.short_pe_instrument.trim() : null,
          ce_hedge_strike: formData.ce_hedge_strike !== '' ? Number(formData.ce_hedge_strike) : null,
          pe_hedge_strike: formData.pe_hedge_strike !== '' ? Number(formData.pe_hedge_strike) : null,
          ce_hedge_strike: hedgeCe,
          pe_hedge_strike: hedgePe,
          ce_hedge_instrument: formData.ce_hedge_instrument ? formData.ce_hedge_instrument.trim() : null,
          pe_hedge_instrument: formData.pe_hedge_instrument ? formData.pe_hedge_instrument.trim() : null,
          ce_hedge_quantity: Number(formData.ce_hedge_quantity),
          pe_hedge_quantity: Number(formData.pe_hedge_quantity),
          ce_hedge_quantity: hedgeCeQty,
          pe_hedge_quantity: hedgePeQty,
          live_or_paper_mode: formData.live_or_paper_mode,
        },
      };

      if (editingTemplate) {
        await apiFetch(`/api/strategy-configurations/${editingTemplate.id}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        });
        showNotification('Template updated successfully.', 'success');
      } else {
        await apiFetch('/api/strategy-configurations', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showNotification('New strategy template created.', 'success');
      }
      setIsModalOpen(false);
      setEditingTemplate(null);
      loadTemplates();
    } catch (err) {
      setTemplateError(err.message);
      showNotification(`Failed to save template: ${err.message}`, 'error');
    }
  };

  const handleDelete = async (templateId) => {
    if (!confirm('Are you sure you want to delete this template?')) return;
    try {
      await apiFetch(`/api/strategy-configurations/${templateId}`, { method: 'DELETE' });
      showNotification('Template deleted.', 'info');
      loadTemplates();
    } catch (err) {
      showNotification(`Delete failed: ${err.message}`, 'error');
    }
  };

  const handleDeploy = async (templateId) => {
    try {
      const run = await apiFetch('/api/strategy-runs', {
        method: 'POST',
        body: JSON.stringify({ template_id: templateId }),
      });
      showNotification(`Draft run ${run.id.substring(0, 8)} created!`, 'success');
      onDeployRun(run.id);
    } catch (err) {
      showNotification(`Deploy failed: ${err.message}`, 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white">Strategy Templates</h2>
          <p className="text-sm text-slate-400 mt-1">
            Pre-freeze parameter blueprints with expiry selection, strike overrides, & risk rules.
          </p>
        </div>
        <button
          onClick={handleOpenCreateModal}
          className="bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold px-4 py-2.5 rounded-lg transition shadow-lg shadow-blue-600/20"
        >
          + Create Template
        </button>
      </div>

      {templates.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-12 text-center text-slate-400">
          <p className="font-semibold text-white mb-2">No templates configured yet</p>
          <p className="text-xs mb-4">Create your first NIFTY Positional Short Strangle template with decay targets and strike rules.</p>
          <button
            onClick={handleOpenCreateModal}
            className="bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold px-4 py-2 rounded-lg transition"
          >
            Create Default Template
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {templates.map((tpl) => (
            <div key={tpl.id} className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between hover:border-slate-700 transition">
              <div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${tpl.parameters?.live_or_paper_mode === 'LIVE' ? 'bg-purple-950 text-purple-400 border border-purple-800' : 'bg-blue-950 text-blue-400 border border-blue-800'}`}>
                      {tpl.parameters?.live_or_paper_mode || 'PAPER'} MODE
                    </span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-medium bg-slate-800 text-slate-300 border border-slate-700">
                      {tpl.parameters?.underlying || 'NIFTY'} • {tpl.parameters?.selected_expiry_date || tpl.parameters?.expiry_rule || 'FOLLOWING_TUESDAY'}
                    </span>
                  </div>
                  <span className="text-[11px] font-mono text-slate-500">{tpl.strategy_code}</span>
                </div>
                <h3 className="font-bold text-white text-base mt-2">{tpl.name}</h3>

                {/* Parameters Grid */}
                <div className="grid grid-cols-2 gap-2 mt-4 text-xs bg-slate-950/60 p-3 rounded-lg border border-slate-800/80">
                  <div>
                    <span className="text-slate-500">Position Qty:</span>{' '}
                    <strong className="text-slate-200">{tpl.parameters?.position_quantity || 50} units</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Combined Target:</span>{' '}
                    <strong className="text-emerald-400">{tpl.parameters?.target_points || 50.0} pts</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Combined SL:</span>{' '}
                    <strong className="text-rose-400">{tpl.parameters?.overall_stop_loss_points || 25.0} pts</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Trailing Trail:</span>{' '}
                    <strong className="text-amber-400">+{tpl.parameters?.trailing_activation_points || 40.0} pts ({tpl.parameters?.trailing_lock_percentage || 80}% lock)</strong>
                  </div>
                  <div className="col-span-2">
                    <span className="text-slate-500">Strike Selection:</span>{' '}
                    {tpl.parameters?.strike_selection_mode === 'MANUAL' ? (
                      <strong className="text-purple-300 font-mono">
                        MANUAL: CE {tpl.parameters?.short_ce_strike || 'Auto'} / PE {tpl.parameters?.short_pe_strike || 'Auto'}
                      </strong>
                    ) : (
                      <strong className="text-blue-300">AUTO (3-Layer Safety Rules)</strong>
                    )}
                    <span className="text-slate-500">Short Legs:</span>{' '}
                    <strong className="text-purple-300 font-mono">
                      CE {tpl.parameters?.short_ce_strike || 'N/A'} / PE {tpl.parameters?.short_pe_strike || 'N/A'}
                    </strong>
                  </div>
                  <div className="col-span-2">
                    <span className="text-slate-500">Mandatory Hedges:</span>{' '}
                    <strong className="text-emerald-300 font-mono">
                      CE {tpl.parameters?.ce_hedge_strike || 'N/A'} ({tpl.parameters?.ce_hedge_quantity || 50}u) / PE {tpl.parameters?.pe_hedge_strike || 'N/A'} ({tpl.parameters?.pe_hedge_quantity || 50}u)
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Imbalance Rule:</span>{' '}
                    <strong className="text-slate-200">{tpl.parameters?.imbalance_threshold || 40}% gap</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Max Rebalances:</span>{' '}
                    <strong className="text-slate-200">{tpl.parameters?.maximum_rebalances || 5}</strong>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between pt-4 mt-4 border-t border-slate-800">
                <div className="flex gap-2">
                  <button
                    onClick={() => handleOpenEditModal(tpl)}
                    className="text-xs text-slate-400 hover:text-slate-200 font-medium"
                  >
                    Edit
                  </button>
                  <span className="text-slate-700">|</span>
                  <button
                    onClick={() => handleDelete(tpl.id)}
                    className="text-xs text-rose-400 hover:text-rose-300 font-medium"
                  >
                    Delete
                  </button>
                </div>

                <button
                  onClick={() => handleDeploy(tpl.id)}
                  className="bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-xs px-3.5 py-1.5 rounded-lg transition shadow-md shadow-emerald-600/20"
                >
                  Deploy Run &rarr;
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Template Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4 overflow-y-auto">
          <div className="bg-slate-900 border border-slate-800 rounded-xl max-w-3xl w-full p-6 my-8 shadow-2xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div>
                <h3 className="font-bold text-lg text-white">
                  {editingTemplate ? 'Edit Strategy Template' : 'New Positional Strangle Template'}
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Configure structural expiry selection, custom strike overrides, and risk targets.
                </p>
              </div>
              <button
                onClick={() => setIsModalOpen(false)}
                className="text-slate-400 hover:text-white text-sm p-1"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateOrUpdate} className="space-y-5 mt-5">
              {templateError && (
                <div role="alert" className="p-3 bg-rose-950/70 border border-rose-800 rounded-lg text-rose-200 text-sm font-medium">
                  <strong>Template was not saved:</strong> {templateError}
                </div>
              )}
              {/* Section 1: General & Expiry Schedule */}
              <div className="bg-slate-950/60 p-4 rounded-xl border border-slate-800/80 space-y-4">
                <span className="text-xs font-bold text-blue-400 uppercase tracking-wider block">
                  1. Underlying & Expiry Schedule
                </span>

                <div>
                  <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                    Template Name
                  </label>
                  <input
                    type="text"
                    required
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-blue-500"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Underlying Asset</label>
                    <select
                      value={formData.underlying}
                      onChange={(e) => setFormData({ ...formData, underlying: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="NIFTY">NIFTY (NIFTY 50)</option>
                      <option value="BANKNIFTY">BANKNIFTY</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Expiry Rule</label>
                    <select
                      value={formData.expiry_rule}
                      onChange={(e) => setFormData({ ...formData, expiry_rule: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="FOLLOWING_TUESDAY">Following Tuesday (Default Spec)</option>
                      <option value="CURRENT_WEEK">Current Week Expiry</option>
                      <option value="SPECIFIC_DATE">Specific Expiry Date</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Target Expiry Date {formData.expiry_rule === 'SPECIFIC_DATE' && <span className="text-rose-400">*</span>}
                    </label>
                    <input
                      type="date"
                      value={formData.selected_expiry_date}
                      onChange={(e) => setFormData({ ...formData, selected_expiry_date: e.target.value })}
                      placeholder="YYYY-MM-DD"
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Entry Day</label>
                    <select
                      value={formData.entry_day}
                      onChange={(e) => setFormData({ ...formData, entry_day: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="WEDNESDAY">Wednesday (Default Spec)</option>
                      <option value="THURSDAY">Thursday</option>
                      <option value="FRIDAY">Friday</option>
                      <option value="MONDAY">Monday</option>
                      <option value="TUESDAY">Tuesday</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Entry Time (HH:MM)</label>
                    <input
                      type="text"
                      pattern="[0-2][0-9]:[0-5][0-9]"
                      required
                      value={formData.entry_time}
                      onChange={(e) => setFormData({ ...formData, entry_time: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Execution Mode</label>
                    <select
                      value={formData.live_or_paper_mode}
                      onChange={(e) => setFormData({ ...formData, live_or_paper_mode: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="PAPER">PAPER (Simulation)</option>
                      <option value="LIVE">LIVE (Real Orders)</option>
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-slate-800/60">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Position Quantity (units)</label>
                    <input
                      type="number"
                      required
                      min={25}
                      step={25}
                      value={formData.position_quantity}
                      onChange={(e) => setFormData({ ...formData, position_quantity: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Strike Window (± strikes around ATM)</label>
                    <input
                      type="number"
                      required
                      min={5}
                      max={100}
                      value={formData.strike_window_size}
                      onChange={(e) => setFormData({ ...formData, strike_window_size: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                </div>
              </div>

              {/* Section 2: User-Defined Strikes & Mandatory Protective Hedges */}
              <div className="bg-slate-950/60 p-4 rounded-xl border border-slate-800/80 space-y-4">
                <div>
                  <span className="text-xs font-bold text-purple-400 uppercase tracking-wider block">
                    2. User-Defined Strikes & Mandatory Protective Hedges
                  </span>
                  <p className="text-[11px] text-slate-400 mt-0.5">
                    Configure all 4 legs explicitly. Real exchange option contracts will be resolved for these strikes. Protective hedges are strictly required.
                  </p>
                </div>

                {/* Sub-card A: Short Strangle Legs (Sell) */}
                <div className="bg-slate-900/70 p-3.5 rounded-lg border border-purple-900/40 space-y-3">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 text-[10px] font-bold rounded bg-purple-950 text-purple-300 border border-purple-800">SELL LEGS</span>
                    <span className="text-xs font-semibold text-white">Short Strangle Positions (Decay Generation)</span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        Short CE Strike <span className="text-rose-400">*</span>
                      </label>
                      <input
                        type="number"
                        step="50"
                        required
                        placeholder="e.g. 25200"
                        value={formData.short_ce_strike}
                        onChange={(e) => setFormData({ ...formData, short_ce_strike: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-white focus:border-purple-500"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        Short PE Strike <span className="text-rose-400">*</span>
                      </label>
                      <input
                        type="number"
                        step="50"
                        required
                        placeholder="e.g. 24800"
                        value={formData.short_pe_strike}
                        onChange={(e) => setFormData({ ...formData, short_pe_strike: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-white focus:border-purple-500"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-slate-400 mb-1">Short CE Symbol Override (Optional)</label>
                      <input
                        type="text"
                        placeholder="e.g. NIFTY24OCT25200CE"
                        value={formData.short_ce_instrument}
                        onChange={(e) => setFormData({ ...formData, short_ce_instrument: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-slate-400 mb-1">Short PE Symbol Override (Optional)</label>
                      <input
                        type="text"
                        placeholder="e.g. NIFTY24OCT24800PE"
                        value={formData.short_pe_instrument}
                        onChange={(e) => setFormData({ ...formData, short_pe_instrument: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                      />
                    </div>
                  </div>
                </div>

                {/* Sub-card B: Protective Wings (Buy Hedges - Mandatory) */}
                <div className="bg-slate-900/70 p-3.5 rounded-lg border border-emerald-900/40 space-y-3">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 text-[10px] font-bold rounded bg-emerald-950 text-emerald-300 border border-emerald-800">BUY HEDGES</span>
                    <span className="text-xs font-semibold text-white">Protective Wings (Mandatory Risk Mitigation)</span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        CE Hedge Strike (OTM &gt; Short CE) <span className="text-rose-400">*</span>
                      </label>
                      <input
                        type="number"
                        step="50"
                        required
                        placeholder="e.g. 25600"
                        value={formData.ce_hedge_strike}
                        onChange={(e) => setFormData({ ...formData, ce_hedge_strike: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-white focus:border-emerald-500"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        PE Hedge Strike (OTM &lt; Short PE) <span className="text-rose-400">*</span>
                      </label>
                      <input
                        type="number"
                        step="50"
                        required
                        placeholder="e.g. 24400"
                        value={formData.pe_hedge_strike}
                        onChange={(e) => setFormData({ ...formData, pe_hedge_strike: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-white focus:border-emerald-500"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        CE Hedge Quantity (units &ge; Position Qty) <span className="text-rose-400">*</span>
                      </label>
                      <input
                        type="number"
                        required
                        min={formData.position_quantity}
                        value={formData.ce_hedge_quantity}
                        onChange={(e) => setFormData({ ...formData, ce_hedge_quantity: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-white focus:border-emerald-500"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                        PE Hedge Quantity (units &ge; Position Qty) <span className="text-rose-400">*</span>
                      </label>
                      <input
                        type="number"
                        required
                        min={formData.position_quantity}
                        value={formData.pe_hedge_quantity}
                        onChange={(e) => setFormData({ ...formData, pe_hedge_quantity: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-white focus:border-emerald-500"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-slate-400 mb-1">CE Hedge Symbol Override (Optional)</label>
                      <input
                        type="text"
                        placeholder="e.g. NIFTY24OCT25600CE"
                        value={formData.ce_hedge_instrument}
                        onChange={(e) => setFormData({ ...formData, ce_hedge_instrument: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] text-slate-400 mb-1">PE Hedge Symbol Override (Optional)</label>
                      <input
                        type="text"
                        placeholder="e.g. NIFTY24OCT24400PE"
                        value={formData.pe_hedge_instrument}
                        onChange={(e) => setFormData({ ...formData, pe_hedge_instrument: e.target.value })}
                        className="w-full bg-slate-950 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                      />
                    </div>
                  </div>
                </div>
              </div>

              {/* Section 3: Risk Management & Dynamic Trailing Stop */}
              <div className="bg-slate-950/60 p-4 rounded-xl border border-slate-800 space-y-3">
                <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider block">
                  3. Risk Management & Dynamic Trailing Stop
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Combined Target (pts)
                    </label>
                    <input
                      type="number"
                      step="0.5"
                      required
                      value={formData.target_points}
                      onChange={(e) => handleTargetChange(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Trailing Activation % (Spec Rule 20)
                    </label>
                    <input
                      type="number"
                      step="1"
                      min={10}
                      max={100}
                      required
                      value={formData.trailing_activation_percentage}
                      onChange={(e) => handleTrailingPctChange(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Trailing Activation (pts auto-calc)
                    </label>
                    <input
                      type="number"
                      step="0.5"
                      required
                      value={formData.trailing_activation_points}
                      onChange={(e) => setFormData({ ...formData, trailing_activation_points: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-amber-300 font-semibold"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Trailing Floor Lock %
                    </label>
                    <input
                      type="number"
                      step="1"
                      min={10}
                      max={100}
                      required
                      value={formData.trailing_lock_percentage}
                      onChange={(e) => setFormData({ ...formData, trailing_lock_percentage: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Combined SL (pts adverse)
                    </label>
                    <input
                      type="number"
                      step="0.5"
                      required
                      value={formData.overall_stop_loss_points}
                      onChange={(e) => setFormData({ ...formData, overall_stop_loss_points: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Leg SL % Premium Spike
                    </label>
                    <input
                      type="number"
                      step="1"
                      required
                      value={formData.individual_leg_stop_loss_percentage}
                      onChange={(e) => setFormData({ ...formData, individual_leg_stop_loss_percentage: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Imbalance Threshold %
                    </label>
                    <input
                      type="number"
                      step="1"
                      required
                      value={formData.imbalance_threshold}
                      onChange={(e) => setFormData({ ...formData, imbalance_threshold: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Maximum Rebalances
                    </label>
                    <input
                      type="number"
                      step="1"
                      min={0}
                      max={20}
                      required
                      value={formData.maximum_rebalances}
                      onChange={(e) => setFormData({ ...formData, maximum_rebalances: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                      Order Retry Count
                    </label>
                    <input
                      type="number"
                      step="1"
                      min={1}
                      max={10}
                      required
                      value={formData.order_retry_count}
                      onChange={(e) => setFormData({ ...formData, order_retry_count: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                </div>
              </div>

              {/* Section 4: Protective Hedges */}
              <div className="bg-slate-950/60 p-4 rounded-xl border border-slate-800 space-y-3">
                <span className="text-xs font-bold text-slate-300 uppercase tracking-wider block">
                  4. Protective Hedges
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">CE Hedge Quantity (units)</label>
                    <input
                      type="number"
                      required
                      min={formData.position_quantity}
                      value={formData.ce_hedge_quantity}
                      onChange={(e) => setFormData({ ...formData, ce_hedge_quantity: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">PE Hedge Quantity (units)</label>
                    <input
                      type="number"
                      required
                      min={formData.position_quantity}
                      value={formData.pe_hedge_quantity}
                      onChange={(e) => setFormData({ ...formData, pe_hedge_quantity: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                    />
                  </div>
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="px-4 py-2 rounded-lg text-xs font-semibold bg-slate-800 text-slate-300 hover:bg-slate-700 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-5 py-2 rounded-lg text-xs font-semibold bg-blue-600 text-white hover:bg-blue-500 shadow-md shadow-blue-600/20 transition"
                >
                  Save Template
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

// --- Strategy Runs View Component ---
function RunsView({ onSelectRun, showNotification }) {
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadRuns = async () => {
    try {
      const data = await apiFetch('/api/strategy-runs');
      setRuns(data || []);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRuns();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white">Strategy Execution Runs</h2>
          <p className="text-sm text-slate-400 mt-1">
            Complete lifecycle history: DRAFT &rarr; ACTIVE &rarr; EXITED / COMPLETED
          </p>
        </div>
        <button
          onClick={loadRuns}
          className="text-xs bg-slate-900 hover:bg-slate-800 border border-slate-800 px-3 py-2 rounded-lg text-slate-300 font-semibold"
        >
          🔄 Refresh
        </button>
      </div>

      {/* Execution Architecture Status Banner */}
      <div className="bg-slate-900 border border-blue-900/60 rounded-xl p-4 flex flex-col md:flex-row items-start md:items-center justify-between gap-4 shadow-md">
        <div className="flex items-start gap-3">
          <span className="text-xl">⚙️</span>
          <div className="text-xs">
            <span className="font-bold text-white block">Execution Architecture: Web App vs. Worker Engine</span>
            <p className="text-slate-400 mt-0.5">
              Clicking <strong>Start Run</strong> executes initial entry orders. Continuous real-time tick streaming, trailing stop floor ratcheting, and automated rebalances/exits are handled by the background worker daemon:
            </p>
          </div>
        </div>
        <div className="bg-slate-950 px-3 py-2 rounded-lg border border-slate-800 text-blue-400 font-mono text-xs whitespace-nowrap">
          python -m app.engine.worker
        </div>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        {runs.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-sm">
            No strategy runs exist yet. Go to Templates to deploy a new run.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/60 text-slate-400 uppercase tracking-wider border-b border-slate-800">
                <tr>
                  <th className="py-3 px-4">Run ID</th>
                  <th className="py-3 px-4">Strategy</th>
                  <th className="py-3 px-4">Mode</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Started At</th>
                  <th className="py-3 px-4">Ended At</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {runs.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-800/40 transition">
                    <td className="py-3 px-4 font-mono font-medium text-slate-200">
                      {r.id.substring(0, 8)}...
                    </td>
                    <td className="py-3 px-4 text-slate-300">{r.strategy_code}</td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${r.mode === 'LIVE' ? 'bg-purple-950 text-purple-400 border border-purple-800/50' : 'bg-blue-950 text-blue-400 border border-blue-800/50'}`}>
                        {r.mode}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        r.status === 'ACTIVE' ? 'bg-emerald-950 text-emerald-400 border border-emerald-800/50' :
                        r.status === 'DRAFT' ? 'bg-amber-950 text-amber-400 border border-amber-800/50' :
                        'bg-slate-800 text-slate-400 border border-slate-700'
                      }`}>
                        {r.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-slate-400">
                      {r.started_at ? new Date(r.started_at).toLocaleTimeString() : '-'}
                    </td>
                    <td className="py-3 px-4 text-slate-400">
                      {r.ended_at ? new Date(r.ended_at).toLocaleTimeString() : '-'}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => onSelectRun(r.id)}
                        className="bg-blue-600/20 hover:bg-blue-600/40 text-blue-400 font-semibold px-3 py-1 rounded text-xs transition border border-blue-800/40"
                      >
                        Inspect &rarr;
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

// --- Live Run Detail & Real-Time Monitoring Component ---
function RunDetailView({ runId, onBack, showNotification }) {
  const [run, setRun] = useState(null);
  const [pnl, setPnl] = useState(null);
  const [legs, setLegs] = useState([]);
  const [orders, setOrders] = useState([]);
  const [events, setEvents] = useState([]);
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState(null);
  const [frozenConfiguration, setFrozenConfiguration] = useState(null);
  const [configurationLoading, setConfigurationLoading] = useState(false);
  const [configurationError, setConfigurationError] = useState(null);
  const [showConfiguration, setShowConfiguration] = useState(false);

  const fetchRunData = useCallback(async () => {
    try {
      const [r, p, l, o, e] = await Promise.all([
        apiFetch(`/api/strategy-runs/${runId}`),
        apiFetch(`/api/strategy-runs/${runId}/pnl`).catch(() => null),
        apiFetch(`/api/strategy-runs/${runId}/positions`).catch(() => []),
        apiFetch(`/api/strategy-runs/${runId}/orders`).catch(() => []),
        apiFetch(`/api/strategy-runs/${runId}/events`).catch(() => []),
      ]);
      setRun(r);
      setPnl(p);
      setLegs(l || []);
      setOrders(o || []);
      setEvents(e || []);
    } catch (err) {
      console.error('Error polling run data:', err);
    }
  }, [runId]);

  // Fetch this specific run once when its monitor view opens.
  useEffect(() => {
    fetchRunData();
  }, [fetchRunData]);

  // Live telemetry polling ONLY when run is ACTIVE (Spec Requirement)
  useEffect(() => {
    if (run && run.status === 'ACTIVE') {
      const interval = setInterval(fetchRunData, 2500);
      return () => clearInterval(interval);
    }
  }, [run?.status, fetchRunData]);

  const handleViewConfiguration = async () => {
    setShowConfiguration(true);
    if (frozenConfiguration || configurationLoading) return;

    setConfigurationLoading(true);
    setConfigurationError(null);
    try {
      const config = await apiFetch(`/api/strategy-runs/${runId}/configuration`);
      setFrozenConfiguration(config);
    } catch (err) {
      setConfigurationError(err.message);
    } finally {
      setConfigurationLoading(false);
    }
  };

  const handleStartRun = async () => {
    setActionLoading(true);
    setActionError(null);
    try {
      await apiFetch(`/api/strategy-runs/${runId}/start`, { method: 'POST' });
      showNotification('Run started! Short strangle legs and hedges submitted.', 'success');
      fetchRunData();
    } catch (err) {
      setActionError(err.message);
      showNotification(`Failed to start run: ${err.message}`, 'error');
    } finally {
      setActionLoading(false);
    }
  };

  const handleExitRun = async () => {
    if (!confirm('Execute emergency exit for all positions in this run?')) return;
    setActionLoading(true);
    setActionError(null);
    try {
      await apiFetch(`/api/strategy-runs/${runId}/exit`, { method: 'POST' });
      showNotification('Exit orders executed. Run marked as EXITED.', 'info');
      fetchRunData();
    } catch (err) {
      setActionError(err.message);
      showNotification(`Exit failed: ${err.message}`, 'error');
    } finally {
      setActionLoading(false);
    }
  };

  if (!run) {
    return (
      <div className="flex h-64 items-center justify-center text-slate-400">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-blue-500 border-t-transparent mr-2"></div>
        Loading run telemetry...
      </div>
    );
  }

  const snapshotParams = run.snapshot?.parameters || {};
  const targetPts = snapshotParams.target_points || 0.0;
  const stopLossPts = snapshotParams.overall_stop_loss_points || 0.0;
  const trailingPts = snapshotParams.trailing_activation_points || 0.0;

  return (
    <div className="space-y-6">
      {actionError && (
        <div role="alert" className="p-4 bg-rose-950/70 border border-rose-800 rounded-xl text-rose-200 text-sm font-medium">
          <strong>Action failed:</strong> {actionError}
        </div>
      )}
      {/* Top Header Card */}
      <div className="bg-slate-900 border border-slate-800 p-6 rounded-xl flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <button
            onClick={onBack}
            className="text-xs text-slate-400 hover:text-slate-200 mb-2 flex items-center gap-1 font-medium"
          >
            &larr; Back to Strategy Runs
          </button>
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-bold font-mono text-white">{run.id}</h2>
            <span className={`px-2.5 py-0.5 rounded text-xs font-bold ${
              run.status === 'ACTIVE' ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' :
              run.status === 'DRAFT' ? 'bg-amber-950 text-amber-400 border border-amber-800' :
              'bg-slate-800 text-slate-400 border border-slate-700'
            }`}>
              {run.status}
            </span>
            <span className={`px-2 py-0.5 rounded text-xs font-bold ${run.mode === 'LIVE' ? 'bg-purple-950 text-purple-400 border border-purple-800' : 'bg-blue-950 text-blue-400 border border-blue-800'}`}>
              {run.mode}
            </span>
          </div>
          <div className="text-xs text-slate-400 mt-1">
            Strategy: <strong className="text-slate-200">{run.strategy_code}</strong> | Started: {run.started_at ? new Date(run.started_at).toLocaleTimeString() : 'Not started'}
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-3">
          <button
            onClick={handleViewConfiguration}
            className="bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold px-4 py-2 rounded-lg text-xs transition border border-slate-700"
          >
            See Strategy Config
          </button>
          {run.status === 'DRAFT' && (
            <button
              onClick={handleStartRun}
              disabled={actionLoading}
              className="bg-emerald-600 hover:bg-emerald-500 active:bg-emerald-700 text-white font-semibold px-5 py-2 rounded-lg text-xs transition shadow-lg shadow-emerald-600/20 disabled:opacity-50"
            >
              {actionLoading ? 'Entering Market...' : '▶ Start Run'}
            </button>
          )}
          {run.status === 'ACTIVE' && (
            <button
              onClick={handleExitRun}
              disabled={actionLoading}
              className="bg-rose-600 hover:bg-rose-500 active:bg-rose-700 text-white font-semibold px-5 py-2 rounded-lg text-xs transition shadow-lg shadow-rose-600/20 disabled:opacity-50"
            >
              {actionLoading ? 'Exiting...' : '✕ Exit Position'}
            </button>
          )}
        </div>
      </div>

      {showConfiguration && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-label="Frozen strategy configuration">
          <div className="bg-slate-900 border border-slate-800 rounded-xl max-w-3xl w-full max-h-[90vh] overflow-y-auto p-6 shadow-2xl">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div>
                <h3 className="font-bold text-lg text-white">Frozen Strategy Configuration</h3>
                <p className="text-xs text-slate-400 mt-1">Read-only snapshot used by this run.</p>
              </div>
              <button
                onClick={() => setShowConfiguration(false)}
                className="text-slate-400 hover:text-white text-sm p-1"
              >
                ✕
              </button>
            </div>

            {configurationLoading && (
              <div className="py-8 text-center text-slate-400 text-sm">Loading frozen configuration...</div>
            )}
            {configurationError && (
              <div role="alert" className="mt-5 p-3 bg-rose-950/70 border border-rose-800 rounded-lg text-rose-200 text-sm">
                Failed to load configuration: {configurationError}
              </div>
            )}
            {frozenConfiguration && (
              <div className="mt-5 space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  <div className="bg-slate-950/60 border border-slate-800 rounded-lg p-3">
                    <div className="text-slate-500 uppercase font-semibold">Strategy</div>
                    <div className="text-slate-200 font-mono mt-1">{frozenConfiguration.strategy_code}</div>
                  </div>
                  <div className="bg-slate-950/60 border border-slate-800 rounded-lg p-3">
                    <div className="text-slate-500 uppercase font-semibold">Version</div>
                    <div className="text-slate-200 font-mono mt-1">{frozenConfiguration.strategy_version}</div>
                  </div>
                  <div className="bg-slate-950/60 border border-slate-800 rounded-lg p-3">
                    <div className="text-slate-500 uppercase font-semibold">Frozen At</div>
                    <div className="text-slate-200 mt-1">{new Date(frozenConfiguration.frozen_at).toLocaleString()}</div>
                  </div>
                </div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Frozen Parameters
                  <textarea
                    readOnly
                    value={JSON.stringify(frozenConfiguration.parameters || frozenConfiguration, null, 2)}
                    rows={18}
                    className="mt-2 w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-slate-200 font-mono resize-y focus:outline-none"
                  />
                </label>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Failure or Exit Reasons */}
      {run.start_failure_reason && (
        <div className="p-4 bg-rose-950/70 border border-rose-800 rounded-xl text-rose-300 text-xs font-medium">
          <strong>Entry Submission Failed:</strong> {run.start_failure_reason}
        </div>
      )}
      {run.exit_reason && (
        <div className="p-4 bg-slate-900 border border-slate-800 rounded-xl text-slate-400 text-xs font-medium">
          <strong>Exited Strategy Reason:</strong> {run.exit_reason}
        </div>
      )}

      {/* Background Worker Notification */}
      {run.status === 'ACTIVE' && (
        <div className="bg-slate-900 border border-emerald-900/60 rounded-xl p-4 flex flex-col md:flex-row items-start md:items-center justify-between gap-3 shadow-md">
          <div className="flex items-start gap-3">
            <span className="text-xl">📡</span>
            <div className="text-xs">
              <span className="font-bold text-emerald-400 block">Position Active • Worker Daemon Ingestion</span>
              <p className="text-slate-400 mt-0.5">
                Ensure the background worker is running to stream live ticks, ratchet profit floors, and trigger automated exits:
              </p>
            </div>
          </div>
          <code className="bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800 text-emerald-400 font-mono text-xs whitespace-nowrap">
            python -m app.engine.worker
          </code>
        </div>
      )}

      {/* Live KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Combined Premium & Harvested Decay */}
        <div className="bg-slate-900 border border-slate-800 p-5 rounded-xl">
          <div className="text-xs font-semibold text-slate-400 uppercase">Combined Premium & Target</div>
          <div className="text-2xl font-bold font-mono text-white mt-2">
            {pnl ? pnl.combined_premium.toFixed(1) : '0.0'} <span className="text-xs font-normal text-slate-400">pts LTP</span>
          </div>
          <div className="mt-2 text-xs text-slate-400">
            Decay Captured: <strong className="text-emerald-400">{pnl ? (pnl.profit_points || 0.0).toFixed(1) : '0.0'} pts</strong> / Target: <strong className="text-slate-200">{targetPts} pts</strong>
          </div>
          <div className="w-full bg-slate-800 rounded-full h-1.5 mt-3 overflow-hidden">
            <div
              className="bg-emerald-500 h-1.5 transition-all duration-500"
              style={{ width: `${Math.min(Math.max(((pnl?.profit_points || 0) / targetPts) * 100, 0), 100)}%` }}
            ></div>
          </div>
        </div>

        {/* Trailing Stop Floor Protection */}
        <div className="bg-slate-900 border border-slate-800 p-5 rounded-xl">
          <div className="text-xs font-semibold text-slate-400 uppercase">Trailing Protection (Rule 2)</div>
          <div className="mt-2 flex items-center gap-2">
            <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${pnl?.trailing_active ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' : 'bg-slate-800 text-slate-400'}`}>
              {pnl?.trailing_active ? 'TRAILING ACTIVE' : `INACTIVE (< ${trailingPts} pts)`}
            </span>
          </div>
          <div className="text-xs text-slate-400 mt-2">
            Protected Floor: <strong className="text-amber-400">{pnl ? pnl.trailing_floor_points.toFixed(1) : `-${stopLossPts}`} pts</strong>
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Peak Profit: {pnl ? pnl.max_profit_points.toFixed(1) : '0.0'} pts | Locks 80%
          </div>
        </div>

        {/* Total Net PnL */}
        <div className="bg-slate-900 border border-slate-800 p-5 rounded-xl">
          <div className="text-xs font-semibold text-slate-400 uppercase">Net Strategy PnL</div>
          <div className={`text-2xl font-bold font-mono mt-2 ${(pnl?.net_pnl || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
            ₹{pnl ? pnl.net_pnl.toFixed(2) : '0.00'}
          </div>
          <div className="text-xs text-slate-400 mt-2 flex gap-3">
            <span>Unrealized: <strong className="text-slate-300">₹{pnl ? pnl.unrealized_pnl.toFixed(2) : '0.00'}</strong></span>
            <span>Realized: <strong className="text-slate-300">₹{pnl ? pnl.realized_pnl.toFixed(2) : '0.00'}</strong></span>
          </div>
        </div>
      </div>

      {/* Active Position Legs Table */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
        <div className="p-4 border-b border-slate-800">
          <h3 className="font-semibold text-sm text-white">Active Position Legs</h3>
        </div>
        {legs.length === 0 ? (
          <div className="p-6 text-center text-slate-500 text-xs">
            No open position legs held for this run.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/60 text-slate-400 uppercase tracking-wider border-b border-slate-800">
                <tr>
                  <th className="py-2.5 px-4">Leg Type</th>
                  <th className="py-2.5 px-4">Instrument</th>
                  <th className="py-2.5 px-4">Quantity</th>
                  <th className="py-2.5 px-4">Entry Ref Price</th>
                  <th className="py-2.5 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                {legs.map((leg) => (
                  <tr key={leg.id} className="hover:bg-slate-800/40">
                    <td className="py-2.5 px-4 font-sans font-bold text-slate-200">
                      {leg.leg_type}
                    </td>
                    <td className="py-2.5 px-4 text-blue-300 font-semibold">{leg.tradingsymbol}</td>
                    <td className="py-2.5 px-4 text-slate-300">{leg.current_quantity}</td>
                    <td className="py-2.5 px-4 text-slate-300">₹{(leg.entry_reference_price || 0).toFixed(2)}</td>
                    <td className="py-2.5 px-4">
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-950 text-emerald-400 border border-emerald-800/60 font-sans">
                        {leg.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Audit Events and Orders History Tabs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Execution Orders */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
          <div className="p-4 border-b border-slate-800">
            <h3 className="font-semibold text-sm text-white">Execution Orders</h3>
          </div>
          {orders.length === 0 ? (
            <div className="p-6 text-center text-slate-500 text-xs">No orders placed.</div>
          ) : (
            <div className="max-h-64 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-950/60 text-slate-400 uppercase tracking-wider sticky top-0 border-b border-slate-800">
                  <tr>
                    <th className="py-2 px-3">Operation</th>
                    <th className="py-2 px-3">Side</th>
                    <th className="py-2 px-3">Qty</th>
                    <th className="py-2 px-3">Avg Price</th>
                    <th className="py-2 px-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 font-mono">
                  {orders.map((o) => (
                    <tr key={o.id} className="hover:bg-slate-800/30">
                      <td className="py-2 px-3 font-sans text-slate-300">{o.operation}</td>
                      <td className="py-2 px-3">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold font-sans ${o.transaction_type === 'BUY' ? 'bg-blue-950 text-blue-400' : 'bg-amber-950 text-amber-400'}`}>
                          {o.transaction_type}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-300">{o.filled_quantity}/{o.requested_quantity}</td>
                      <td className="py-2 px-3 text-slate-300">₹{(o.average_fill_price || 0).toFixed(2)}</td>
                      <td className="py-2 px-3">
                        <span className="text-[10px] text-emerald-400 font-sans">{o.status}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Audit Events Log */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
          <div className="p-4 border-b border-slate-800">
            <h3 className="font-semibold text-sm text-white">Strategy Audit Events</h3>
          </div>
          {events.length === 0 ? (
            <div className="p-6 text-center text-slate-500 text-xs">No audit events logged.</div>
          ) : (
            <div className="max-h-64 overflow-y-auto divide-y divide-slate-800/60 p-3 space-y-2">
              {events.map((e) => (
                <div key={e.id} className="pt-2 text-xs">
                  <div className="flex items-center justify-between text-[11px] text-slate-500 mb-0.5">
                    <span className="font-mono">{new Date(e.occurred_at).toLocaleTimeString()}</span>
                    <span className={`px-1.5 py-0.2 rounded text-[9px] font-bold ${
                      e.severity === 'ERROR' || e.severity === 'CRITICAL' ? 'bg-rose-950 text-rose-400' :
                      e.severity === 'WARNING' ? 'bg-amber-950 text-amber-400' :
                      'bg-blue-950 text-blue-400'
                    }`}>
                      {e.action_reason}
                    </span>
                  </div>
                  <div className="text-slate-300 font-medium">{e.message}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// Render React App
const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(<App />);
