import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

export interface ChatTaskStatus {
  status: 'queued' | 'processing' | 'completed' | 'failed';
  result: { content: string } | null;
  error:  string | null;
}

@Injectable({ providedIn: 'root' })
export class ChatService {

  private apiUrl = environment.apiUrl;

  constructor(private http: HttpClient) {}

  createConversation() {
    return this.http.post<{ conversation_id: string }>(`${this.apiUrl}/chat/conversations`, {});
  }

  sendMessage(conversationId: string, content: string) {
    return this.http.post<{ task_id: string; message_id: string }>(
      `${this.apiUrl}/chat/conversations/${conversationId}/messages`,
      { content }
    );
  }

  getTask(taskId: string) {
    return this.http.get<ChatTaskStatus>(`${this.apiUrl}/chat/tasks/${taskId}`);
  }
}
