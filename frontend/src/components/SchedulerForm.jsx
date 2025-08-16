import React, { useState, useEffect } from 'react';
import { useForm } from 'react-hook-form';
import axios from 'axios';
import dayjs from 'dayjs';
import utc from 'dayjs/plugin/utc';
import timezone from 'dayjs/plugin/timezone';

dayjs.extend(utc);
dayjs.extend(timezone);

const SchedulerForm = ({ onScheduleSuccess }) => {
  const { register, handleSubmit, reset, formState: { errors } } = useForm();
  const [groups, setGroups] = useState([]);
  const [timezones, setTimezones] = useState([]);
  const [responseMessage, setResponseMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    // Fetch groups
    axios.get(`${import.meta.env.VITE_API_URL}/api/groups?include=contacts`)
      .then(response => {
        setGroups(response.data);
      })
      .catch(error => {
        console.error('Error fetching groups:', error);
        setResponseMessage('Error fetching groups.');
      });

    // Populate timezones: try Day.js tz names, fallback to a curated list
    try {
      const names = (dayjs.tz && typeof dayjs.tz.names === 'function') ? dayjs.tz.names() : [];
      if (Array.isArray(names) && names.length > 0) {
        setTimezones(names);
        return;
      }
    } catch (e) {
      // ignore and use fallback
    }
    const fallback = [
      'UTC',
      'America/Los_Angeles', 'America/Denver', 'America/Chicago', 'America/New_York',
      'America/Mexico_City', 'America/Bogota', 'America/Lima', 'America/Santiago',
      'America/Argentina/Buenos_Aires',
      'Europe/London', 'Europe/Madrid', 'Europe/Berlin', 'Europe/Paris',
    ];
    // Include guessed local zone at the top if available
    const guessed = (dayjs.tz && typeof dayjs.tz.guess === 'function') ? dayjs.tz.guess() : null;
    const list = guessed && !fallback.includes(guessed) ? [guessed, ...fallback] : fallback;
    setTimezones(list);
  }, []);

  const onSubmit = async (data) => {
    setIsSubmitting(true);
    setResponseMessage('');
    try {
      const sendAtLocal = dayjs(data.send_at_local).format(); // dayjs handles local time parsing
      const payload = {
        content: data.content,
        send_at_local: sendAtLocal,
        timezone: data.timezone,
        group_ids: data.group_ids.map(id => parseInt(id)),
      };

      const response = await axios.post(`${import.meta.env.VITE_API_URL}/api/schedules`, payload);
      setResponseMessage('Message scheduled successfully!');
      reset(); // Clear form
      if (onScheduleSuccess) {
        onScheduleSuccess();
      }
    } catch (error) {
      console.error('Error scheduling message:', error.response ? error.response.data : error.message);
      setResponseMessage(`Error: ${error.response?.data?.detail || error.message}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="bg-white p-8 rounded-lg shadow-md w-full max-w-2xl mx-auto">
      <h2 className="text-2xl font-bold mb-6 text-center text-gray-800">Schedule New Message</h2>
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <div>
          <label htmlFor="content" className="block text-sm font-medium text-gray-700">Message Content</label>
          <textarea
            id="content"
            {...register('content', { required: 'Message content is required' })}
            rows="4"
            className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm p-2 border"
          ></textarea>
          {errors.content && <p className="mt-1 text-sm text-red-600">{errors.content.message}</p>}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="send_at_local" className="block text-sm font-medium text-gray-700">Scheduled Date and Time (Local)</label>
            <input
              type="datetime-local"
              id="send_at_local"
              {...register('send_at_local', { required: 'Scheduled date and time is required' })}
              className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm p-2 border"
            />
            {errors.send_at_local && <p className="mt-1 text-sm text-red-600">{errors.send_at_local.message}</p>}
          </div>
          <div>
            <label htmlFor="timezone" className="block text-sm font-medium text-gray-700">Timezone</label>
            <select
              id="timezone"
              {...register('timezone', { required: 'Timezone is required' })}
              className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm p-2 border bg-white"
            >
              <option value="">Select a timezone</option>
              {timezones.map(tz => (
                <option key={tz} value={tz}>{tz}</option>
              ))}
            </select>
            {errors.timezone && <p className="mt-1 text-sm text-red-600">{errors.timezone.message}</p>}
          </div>
        </div>

        <div>
          <label htmlFor="group_ids" className="block text-sm font-medium text-gray-700">Select Groups</label>
          <select
            id="group_ids"
            {...register('group_ids', { required: 'At least one group must be selected' })}
            multiple
            className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm p-2 border h-32"
          >
            {groups.map(group => (
              <option key={group.id} value={group.id}>{group.name} ({group.contacts.length} contacts)</option>
            ))}
          </select>
          {errors.group_ids && <p className="mt-1 text-sm text-red-600">{errors.group_ids.message}</p>}
        </div>

        <button
          type="submit"
          className="w-full flex justify-center py-2 px-4 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500"
          disabled={isSubmitting}
        >
          {isSubmitting ? 'Scheduling...' : 'Schedule Message'}
        </button>
      </form>
      {responseMessage && (
        <p className={`mt-4 text-center text-sm ${responseMessage.startsWith('Error') ? 'text-red-600' : 'text-green-600'}`}>
          {responseMessage}
        </p>
      )}
    </div>
  );
};

export default SchedulerForm;
