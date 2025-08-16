import React, { useState, useEffect } from 'react';
import axios from 'axios';
import dayjs from 'dayjs';
import utc from 'dayjs/plugin/utc';
import timezone from 'dayjs/plugin/timezone';

dayjs.extend(utc);
dayjs.extend(timezone);

const ScheduledList = ({ refreshTrigger }) => {
  const [schedules, setSchedules] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    refreshSchedules();
  }, [refreshTrigger]);

  const refreshSchedules = async () => {
    try {
      setLoading(true);
      const response = await axios.get(`${import.meta.env.VITE_API_URL}/api/schedules`);
      setSchedules(response.data);
    } catch (err) {
      setError(err);
      console.error('Error fetching schedules:', err);
    } finally {
      setLoading(false);
    }
  };

  const formatDateTime = (utcDateTime) => {
    return dayjs.utc(utcDateTime).local().format('YYYY-MM-DD HH:mm:ss');
  };

  const getStatusChipClass = (status) => {
    switch (status) {
      case 'scheduled':
        return 'bg-blue-100 text-blue-800';
      case 'sent':
        return 'bg-green-100 text-green-800';
      case 'failed':
        return 'bg-red-100 text-red-800';
      default:
        return 'bg-gray-100 text-gray-800';
    }
  };

  const cancelScheduleIfPending = async (scheduleId) => {
    try {
      await axios.delete(`${import.meta.env.VITE_API_URL}/api/jobs/${scheduleId}`);
      await refreshSchedules();
    } catch (e) {
      console.error('Error cancelling schedule:', e);
    }
  };

  if (loading) return <div className="text-center py-4">Loading scheduled messages...</div>;
  if (error) return <div className="text-center py-4 text-red-600">Error loading schedules: {error.message}</div>;

  return (
    <div className="bg-white p-6 md:p-8 rounded-lg shadow-md w-full max-w-6xl mx-auto mt-8">
      <h2 className="text-2xl font-bold mb-6 text-center text-gray-800">Scheduled Messages</h2>
      {schedules.length === 0 ? (
        <p className="text-center text-gray-600">No messages scheduled yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full table-fixed divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="w-1/2 px-4 md:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Content</th>
                <th className="w-1/5 px-4 md:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Scheduled (Local)</th>
                <th className="w-1/5 px-4 md:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Recipients</th>
                <th className="w-1/12 px-4 md:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                <th className="w-1/6 px-4 md:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {schedules.map((schedule) => {
                const recipientNames = (schedule.recipients || [])
                  .map(r => r.contact?.name || r.contact?.phone_e164)
                  .filter(Boolean);
                const pendingCount = (schedule.recipients || []).filter(r => r.status === 'pending').length;
                const sentCount = (schedule.recipients || []).filter(r => ['sent','delivered','read'].includes(r.status)).length;
                const cancelledCount = (schedule.recipients || []).filter(r => r.status === 'failed' && (r.last_error || '').toLowerCase().startsWith('cancelled by user')).length;
                const total = (schedule.recipients || []).length;
                const hasPending = pendingCount > 0;
                const displayStatus = (() => {
                  if (schedule.status === 'sent' || sentCount === total) return 'sent';
                  if (hasPending) return 'scheduled';
                  if (cancelledCount === total && total > 0) return 'cancelled';
                  return schedule.status; // failed or others
                })();
                return (
                  <tr key={schedule.id}>
                    <td className="px-4 md:px-6 py-3 text-sm text-gray-900 truncate">
                      <div title={schedule.content} className="truncate">
                        {schedule.content}
                      </div>
                    </td>
                    <td className="px-4 md:px-6 py-3 whitespace-nowrap text-sm text-gray-900">{formatDateTime(schedule.send_at_utc)}</td>
                    <td className="px-4 md:px-6 py-3 whitespace-nowrap text-sm text-gray-900">
                      {schedule.recipients && schedule.recipients.length > 0 ? (
                        <span>
                          {schedule.recipients.length} rec.
                          {recipientNames.length > 0 && ` (${recipientNames.slice(0, 2).join(', ')}${recipientNames.length > 2 ? ', …' : ''})`}
                        </span>
                      ) : 'N/A'}
                    </td>
                    <td className="px-4 md:px-6 py-3 whitespace-nowrap">
                      <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${getStatusChipClass(displayStatus)}`}>
                        {displayStatus}
                      </span>
                    </td>
                    <td className="px-4 md:px-6 py-3 whitespace-nowrap text-sm">
                      {displayStatus === 'scheduled' && hasPending ? (
                        <button
                          onClick={() => cancelScheduleIfPending(schedule.id)}
                          className="px-3 py-1 rounded-md bg-red-600 text-white hover:bg-red-700"
                        >
                          Cancel
                        </button>
                      ) : (
                        <span className="text-gray-400 text-xs">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default ScheduledList;
