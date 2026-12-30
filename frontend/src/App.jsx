import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { Play, MessageSquare, UserPlus, Database, Search, CheckCircle2, RefreshCw, BarChart2, Download, TrendingUp, Users, Send, Calendar, Repeat2, Filter, Store, Coffee, Utensils, Stethoscope, Building2 } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';

const API_BASE = 'http://localhost:8000';

const StatCard = ({ icon, label, value, subtext, color }) => (
  <div className="stat-card">
    <div className="stat-icon" style={{ background: `${color}22`, color }}>{icon}</div>
    <div>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {subtext && <div style={{ fontSize: '0.7rem', color: '#9FA6AD', marginTop: '2px' }}>{subtext}</div>}
    </div>
  </div>
);

const CustomTooltip = ({ active, payload, label }) => {
  if (active && payload && payload.length) {
    return (
      <div className="chart-tooltip">
        <div className="tooltip-date">📅 {label}</div>
        {payload.map((p, i) => (
          <div key={i} style={{ color: p.color }}>
            {p.name}: <strong>{p.value}</strong>
          </div>
        ))}
      </div>
    );
  }
  return null;
};

function App() {
  const [status, setStatus] = useState({});
  const [backendOnline, setBackendOnline] = useState(false);
  const [loading, setLoading] = useState({});
  const [leads, setLeads] = useState([]);
  const [stats, setStats] = useState({ total: 0, sent: 0, pending: 0, failed: 0, categories: {} });
  const [analytics, setAnalytics] = useState([]);
  const [followupsDue, setFollowupsDue] = useState(0);

  // Scraper Controls
  const [selectedCategory, setSelectedCategory] = useState('Doctor');
  const [customCategory, setCustomCategory] = useState('');
  const [targetCity, setTargetCity] = useState('Nagpur');
  const [scrapeCount, setScrapeCount] = useState(50);

  // Table Filters
  const [tableCategory, setTableCategory] = useState('All');
  const [tableStatus, setTableStatus] = useState('All');
  const [searchTerm, setSearchTerm] = useState('');

  const fetchAllData = async () => {
    try {
      const statusRes = await axios.get(`${API_BASE}/status`);
      setStatus(statusRes.data);
      setBackendOnline(true);

      const [leadsRes, statsRes, analyticsRes, dueRes] = await Promise.all([
        axios.get(`${API_BASE}/leads`, { params: { category: tableCategory, status: tableStatus, search: searchTerm } }),
        axios.get(`${API_BASE}/stats`),
        axios.get(`${API_BASE}/analytics`),
        axios.get(`${API_BASE}/followups-due`)
      ]);

      setLeads(leadsRes.data || []);
      setStats(statsRes.data || { total: 0, sent: 0, pending: 0, failed: 0, categories: {} });
      setAnalytics(analyticsRes.data || []);
      setFollowupsDue(dueRes.data.count || 0);
    } catch (err) {
      setBackendOnline(false);
    }
  };

  useEffect(() => {
    fetchAllData();
    const interval = setInterval(fetchAllData, 3000);
    return () => clearInterval(interval);
  }, [tableCategory, tableStatus, searchTerm]);

  const activeCategory = selectedCategory === 'Custom' ? (customCategory || 'Business') : selectedCategory;

  const runScraper = async () => {
    setLoading(prev => ({ ...prev, scraper: true }));
    try {
      await axios.post(`${API_BASE}/run-scraper`, {
        category: activeCategory,
        city: targetCity,
        count: parseInt(scrapeCount) || 50
      });
    } catch (err) {
      alert(`Error starting scraper: ${err.message}`);
    }
    setLoading(prev => ({ ...prev, scraper: false }));
  };

  const runTask = async (endpoint, taskId, payload = {}) => {
    setLoading(prev => ({ ...prev, [taskId]: true }));
    try {
      await axios.post(`${API_BASE}/${endpoint}`, payload);
    } catch (err) {
      alert(`Error starting ${taskId}: ${err.message}`);
    }
    setLoading(prev => ({ ...prev, [taskId]: false }));
  };

  return (
    <div className="app">
      <div className="container">

        {/* Header */}
        <header className="header">
          <div>
            <div className="logo">Outreach Engine <span>Automation</span></div>
            <div className="logo-sub">Multi-Category Local Lead Generation & WhatsApp Outreach (Doctors, Cafes, Restaurants, Shops)</div>
          </div>
          <div className={`status-badge ${backendOnline ? 'online' : 'offline'}`}>
            <div className="status-dot"></div>
            {backendOnline ? 'Backend System Online' : 'Backend System Offline'}
          </div>
        </header>

        {/* Category & City Target Bar */}
        <div style={{
          background: 'var(--card)',
          border: '1px solid var(--border)',
          borderRadius: '16px',
          padding: '1.25rem 1.5rem',
          marginBottom: '1.5rem',
          display: 'flex',
          flexWrap: 'wrap',
          gap: '1rem',
          alignItems: 'center',
          justifyContent: 'space-between'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '1px' }}>
              Target Category:
            </span>
            {[
              { id: 'Doctor', label: 'Doctors / Clinics', icon: <Stethoscope size={15} /> },
              { id: 'Cafe', label: 'Cafes / Bakeries', icon: <Coffee size={15} /> },
              { id: 'Restaurant', label: 'Restaurants', icon: <Utensils size={15} /> },
              { id: 'Shop', label: 'Shops & Retail', icon: <Store size={15} /> },
              { id: 'Custom', label: 'Custom Search', icon: <Building2 size={15} /> }
            ].map(cat => (
              <button
                key={cat.id}
                onClick={() => setSelectedCategory(cat.id)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  padding: '0.45rem 0.85rem',
                  borderRadius: '8px',
                  border: selectedCategory === cat.id ? '1px solid var(--yellow)' : '1px solid var(--border)',
                  background: selectedCategory === cat.id ? 'rgba(255,206,27,0.12)' : 'var(--bg2)',
                  color: selectedCategory === cat.id ? 'var(--yellow)' : 'var(--text)',
                  fontSize: '0.8rem',
                  fontWeight: 600,
                  cursor: 'pointer',
                  transition: 'all 0.2s'
                }}
              >
                {cat.icon} {cat.label}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
            {selectedCategory === 'Custom' && (
              <input
                type="text"
                placeholder="Category (e.g. Gyms, Salons)..."
                value={customCategory}
                onChange={e => setCustomCategory(e.target.value)}
                style={{
                  background: 'var(--bg2)',
                  border: '1px solid var(--border)',
                  color: 'var(--text)',
                  padding: '0.45rem 0.75rem',
                  borderRadius: '8px',
                  fontSize: '0.8rem',
                  width: '180px'
                }}
              />
            )}
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)', fontWeight: 600 }}>City:</span>
              <input
                type="text"
                value={targetCity}
                onChange={e => setTargetCity(e.target.value)}
                placeholder="City (e.g. Nagpur)"
                style={{
                  background: 'var(--bg2)',
                  border: '1px solid var(--border)',
                  color: 'var(--text)',
                  padding: '0.45rem 0.75rem',
                  borderRadius: '8px',
                  fontSize: '0.8rem',
                  width: '110px'
                }}
              />
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)', fontWeight: 600 }}>Leads to Scrape:</span>
              <select
                value={scrapeCount}
                onChange={e => setScrapeCount(e.target.value)}
                style={{
                  background: 'var(--bg2)',
                  border: '1px solid var(--border)',
                  color: 'var(--text)',
                  padding: '0.45rem 0.5rem',
                  borderRadius: '8px',
                  fontSize: '0.8rem'
                }}
              >
                <option value={30}>30 Leads</option>
                <option value={50}>50 Leads</option>
                <option value={100}>100 Leads</option>
              </select>
            </div>
          </div>
        </div>

        {/* Stats Row */}
        <div className="stats-row">
          <StatCard
            icon={<Users size={20} />}
            label="Total Leads (Database)"
            value={stats.total}
            subtext={`Doctors (${stats.categories?.Doctor || 0}), Cafes (${stats.categories?.Cafe || 0}), Restaurants (${stats.categories?.Restaurant || 0}), Shops (${stats.categories?.Shop || 0})`}
            color="#FFCE1B"
          />
          <StatCard icon={<Send size={20} />} label="Messages Delivered" value={stats.sent} subtext="Successfully outreach" color="#00ff88" />
          <StatCard icon={<Calendar size={20} />} label="Pending Outreach" value={stats.pending} subtext="Ready to send" color="#7B8FF7" />
          <StatCard icon={<TrendingUp size={20} />} label="Invalid / Skipped" value={stats.failed} subtext="Landlines / No WhatsApp" color="#ff6b6b" />
        </div>

        {/* Action Cards */}
        <div className="grid">
          {/* Lead Generation */}
          <div className={`card ${status.scraper?.status === 'running' ? 'card-active' : ''}`}>
            <div className="card-header">
              <div className="card-icon yellow"><Search size={20} /></div>
              <div>
                <h2>Lead Generation Scraper</h2>
                <p>Scrape Google Maps for <strong>{activeCategory}</strong> in <strong>{targetCity}</strong> with no website.</p>
              </div>
            </div>
            <div className="card-status">
              <span className="status-label">Scraper Status</span>
              <span className={`status-text ${status.scraper?.status === 'running' ? 'text-yellow' : 'text-green'}`}>
                {status.scraper?.message || 'Ready to Scrape'}
              </span>
            </div>
            <button
              className="btn btn-yellow"
              onClick={runScraper}
              disabled={status.scraper?.status === 'running' || !backendOnline}
            >
              {status.scraper?.status === 'running' ? <><RefreshCw size={16} className="spin" /> Scraping {activeCategory}...</> : <><Play size={16} /> Run Scraper ({activeCategory})</>}
            </button>
          </div>

          {/* WhatsApp Setup */}
          <div className={`card ${status.whatsapp_setup?.status === 'running' ? 'card-active' : ''}`}>
            <div className="card-header">
              <div className="card-icon green"><MessageSquare size={20} /></div>
              <div>
                <h2>WhatsApp Link & Setup</h2>
                <p>Link your WhatsApp account by scanning the QR code in the Playwright browser window.</p>
              </div>
            </div>
            <div className="card-status">
              <span className="status-label">Session Status</span>
              <span className={`status-text ${status.whatsapp_setup?.status === 'completed' ? 'text-green' : 'text-yellow'}`}>
                {status.whatsapp_setup?.status === 'completed' ? '✅ Linked & Saved' : '⚠️ Not Linked'}
              </span>
            </div>
            <button
              className="btn btn-green"
              onClick={() => runTask('setup-whatsapp', 'whatsapp_setup')}
              disabled={status.whatsapp_setup?.status === 'running' || !backendOnline}
            >
              {status.whatsapp_setup?.status === 'running' ? <><RefreshCw size={16} className="spin" /> Opening Browser...</> : <><UserPlus size={16} /> Link WhatsApp Session</>}
            </button>
          </div>

          {/* Outreach */}
          <div className={`card ${status.outreach?.status === 'running' ? 'card-active card-glow' : ''}`}>
            <div className="card-header">
              <div className="card-icon blue"><Send size={20} /></div>
              <div>
                <h2>Launch Initial Outreach</h2>
                <p>Send 20 category-tailored WhatsApp messages to <strong>{activeCategory}</strong> without websites.</p>
              </div>
            </div>
            <div className="card-status">
              <span className="status-label">Outreach Status</span>
              <span className={`status-text ${status.outreach?.status === 'running' ? 'text-blue' : status.outreach?.status === 'completed' ? 'text-green' : 'text-dim'}`}>
                {status.outreach?.message || 'Ready to start'}
              </span>
            </div>
            <button
              className="btn btn-white"
              onClick={() => runTask('run-outreach', 'outreach', { category: activeCategory, limit: 20 })}
              disabled={status.outreach?.status === 'running' || !backendOnline}
            >
              {status.outreach?.status === 'running' ? <><RefreshCw size={16} className="spin" /> Sending Messages...</> : <><Play size={16} /> Start Outreach (20 msgs)</>}
            </button>
          </div>

          {/* Follow-up Outreach */}
          <div className={`card ${status.followup?.status === 'running' ? 'card-active' : ''}`}>
            <div className="card-header">
              <div className="card-icon" style={{ background: 'rgba(255,107,107,0.15)', color: '#ff6b6b' }}><Repeat2 size={20} /></div>
              <div>
                <h2>Follow-up Automation</h2>
                <p>Auto-send Day 3, Day 7, and Day 10 follow-up messages to non-responders.</p>
              </div>
            </div>
            <div className="card-status">
              <span className="status-label">Due Today</span>
              <span className={`status-text ${followupsDue > 0 ? 'text-yellow' : 'text-green'}`}>
                {status.followup?.status === 'running'
                  ? status.followup?.message
                  : followupsDue > 0
                    ? `⏰ ${followupsDue} follow-ups due today`
                    : status.followup?.status === 'completed'
                      ? '✅ All follow-ups sent'
                      : '✅ No follow-ups due'}
              </span>
            </div>
            <button
              className="btn"
              style={{
                background: followupsDue > 0 ? 'rgba(255,107,107,0.2)' : 'rgba(255,255,255,0.06)',
                color: followupsDue > 0 ? '#ff6b6b' : '#7D8590',
                border: '1px solid ' + (followupsDue > 0 ? 'rgba(255,107,107,0.4)' : '#21262D')
              }}
              onClick={() => runTask('run-followups', 'followup')}
              disabled={status.followup?.status === 'running' || !backendOnline || followupsDue === 0}
            >
              {status.followup?.status === 'running' ? <><RefreshCw size={16} className="spin" /> Sending Follow-ups...</> : <><Repeat2 size={16} /> Run Follow-ups ({followupsDue})</>}
            </button>
          </div>
        </div>

        {/* Analytics Chart */}
        <div className="card chart-card">
          <div className="chart-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <BarChart2 size={22} color="#FFCE1B" />
              <div>
                <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Scraping vs Outreach Timeline</h2>
                <p style={{ margin: 0, fontSize: '0.8rem', color: '#9FA6AD' }}>Day-wise total leads collected vs initial messages delivered</p>
              </div>
            </div>
            <div className="legend-row">
              <span className="legend-dot yellow"></span><span>Leads Found</span>
              <span className="legend-dot green" style={{ marginLeft: '1rem' }}></span><span>Msgs Sent</span>
            </div>
          </div>

          {analytics.length > 0 ? (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={analytics} margin={{ top: 10, right: 10, left: -10, bottom: 0 }} barGap={4}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e2328" vertical={false} />
                <XAxis dataKey="Date" stroke="#9FA6AD" tick={{ fill: '#9FA6AD', fontSize: 12 }} />
                <YAxis stroke="#9FA6AD" tick={{ fill: '#9FA6AD', fontSize: 12 }} />
                <Tooltip content={<CustomTooltip />} />
                <Bar dataKey="scraped" name="Leads Found" fill="#FFCE1B" radius={[4, 4, 0, 0]} opacity={0.85} />
                <Bar dataKey="sent" name="Msgs Sent" fill="#00ff88" radius={[4, 4, 0, 0]} opacity={0.85} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty-chart">
              <BarChart2 size={36} opacity={0.3} />
              <p>No analytics data available yet. Run the scraper to populate timelines.</p>
            </div>
          )}
        </div>

        {/* Filterable Leads Table */}
        <div className="table-section">
          <div className="table-header" style={{ flexWrap: 'wrap', gap: '1rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Database size={20} color="#FFCE1B" />
              <h2>SQLite Lead Database</h2>
              <span className="badge">{leads.length} leads</span>
            </div>

            {/* Table Filters */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', background: 'var(--card)', border: '1px solid var(--border)', borderRadius: '8px', padding: '0.2rem 0.6rem' }}>
                <Search size={14} color="#7D8590" />
                <input
                  type="text"
                  placeholder="Search name, phone..."
                  value={searchTerm}
                  onChange={e => setSearchTerm(e.target.value)}
                  style={{ background: 'transparent', border: 'none', color: 'var(--text)', fontSize: '0.8rem', outline: 'none', width: '140px' }}
                />
              </div>

              <select
                value={tableCategory}
                onChange={e => setTableCategory(e.target.value)}
                style={{ background: 'var(--card)', border: '1px solid var(--border)', color: 'var(--text)', padding: '0.4rem 0.6rem', borderRadius: '8px', fontSize: '0.8rem' }}
              >
                <option value="All">All Categories</option>
                <option value="Doctor">Doctors</option>
                <option value="Cafe">Cafes</option>
                <option value="Restaurant">Restaurants</option>
                <option value="Shop">Shops</option>
              </select>

              <select
                value={tableStatus}
                onChange={e => setTableStatus(e.target.value)}
                style={{ background: 'var(--card)', border: '1px solid var(--border)', color: 'var(--text)', padding: '0.4rem 0.6rem', borderRadius: '8px', fontSize: '0.8rem' }}
              >
                <option value="All">All Statuses</option>
                <option value="Pending">Pending Only</option>
                <option value="Sent">Sent Only</option>
                <option value="Failed">Failed / Invalid</option>
              </select>

              <a href={`${API_BASE}/download-leads`} download className="btn-download">
                <Download size={15} /> Export Excel
              </a>
            </div>
          </div>

          <div className="data-table">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Business Name</th>
                  <th>Category</th>
                  <th>City</th>
                  <th>Phone</th>
                  <th>Website</th>
                  <th>Scraped On</th>
                  <th>Sent On</th>
                  <th>Status</th>
                  <th>Follow-up</th>
                </tr>
              </thead>
              <tbody>
                {leads.slice(0, 100).map((lead, idx) => (
                  <tr key={lead.id || idx}>
                    <td style={{ color: '#9FA6AD', fontSize: '0.8rem' }}>{idx + 1}</td>
                    <td><strong>{lead.name}</strong></td>
                    <td>
                      <span className="tag" style={{ background: 'rgba(255,206,27,0.1)', color: 'var(--yellow)', border: '1px solid rgba(255,206,27,0.2)' }}>
                        {lead.category || 'Doctor'}
                      </span>
                    </td>
                    <td style={{ color: '#9FA6AD', fontSize: '0.8rem' }}>{lead.city || 'Nagpur'}</td>
                    <td style={{ fontFamily: 'monospace', fontSize: '0.85rem' }}>{lead.phone}</td>
                    <td><span className={`tag ${lead.website === 'N/A' ? 'tag-no' : 'tag-yes'}`}>{lead.website === 'N/A' ? 'No Website' : 'Has Website'}</span></td>
                    <td style={{ color: '#9FA6AD', fontSize: '0.8rem' }}>{lead.date_scraped || '—'}</td>
                    <td style={{ color: '#9FA6AD', fontSize: '0.8rem' }}>{lead.sent_date && lead.sent_date !== 'N/A' ? lead.sent_date : '—'}</td>
                    <td>
                      {lead.message_sent === 'Yes' && <span className="tag tag-sent">Sent ✅</span>}
                      {lead.message_sent === 'No' && <span className="tag tag-pending">Pending</span>}
                      {lead.message_sent === 'Invalid Phone' && <span className="tag tag-error">Bad Phone ❌</span>}
                      {lead.message_sent === 'Not on WhatsApp' && <span className="tag tag-error">No WhatsApp ❌</span>}
                    </td>
                    <td>
                      {lead.message_sent !== 'Yes' ? <span style={{ color: '#7D8590', fontSize: '0.75rem' }}>—</span> :
                        lead.followup_stage == 3 ? <span className="tag" style={{ background: 'rgba(0,255,136,0.12)', color: '#00ff88' }}>🏁 Done (3/3)</span> :
                        lead.followup_stage == 2 ? <span className="tag" style={{ background: 'rgba(123,143,247,0.12)', color: '#7B8FF7' }}>Follow-up 2 ✓</span> :
                        lead.followup_stage == 1 ? <span className="tag" style={{ background: 'rgba(255,206,27,0.12)', color: '#FFCE1B' }}>Follow-up 1 ✓</span> :
                        <span className="tag tag-pending">Awaiting F/U</span>
                      }
                    </td>
                  </tr>
                ))}
                {leads.length === 0 && (
                  <tr><td colSpan="10" className="empty-row">No matching leads found. Run the scraper or adjust filters.</td></tr>
                )}
              </tbody>
            </table>
          </div>
          {leads.length > 100 && (
            <div className="table-footer">Showing 100 of {leads.length} leads. Use search/filter to narrow down results.</div>
          )}
        </div>

      </div>
    </div>
  );
}

export default App;
