import { ChangeDetectorRef, Component, ElementRef, OnDestroy, OnInit, ViewChild } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ChatService } from '../../core/services/chat.service';

interface DisplayMessage {
  role:    'user' | 'assistant' | 'error';
  content: string;
}

const POLL_INTERVAL_MS = 3000;

@Component({
  selector: 'app-chat',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './chat.html',
  styleUrls: ['./chat.css']
})
export class Chat implements OnInit, OnDestroy {

  @ViewChild('scrollAnchor') scrollAnchor?: ElementRef<HTMLDivElement>;

  messages:       DisplayMessage[] = [];
  draft           = '';
  isWaiting       = false;
  conversationId: string | null = null;
  initError       = '';

  private pollTimeoutId: ReturnType<typeof setTimeout> | null = null;

  constructor(private chatService: ChatService, private cdr: ChangeDetectorRef) {}

  ngOnInit(): void {
    this.chatService.createConversation().subscribe({
      next: res => {
        this.conversationId = res.conversation_id;
        this.cdr.detectChanges();
      },
      error: () => {
        this.initError = "Couldn't start a chat session. Please refresh and try again.";
        this.cdr.detectChanges();
      }
    });
  }

  ngOnDestroy(): void {
    if (this.pollTimeoutId !== null) {
      clearTimeout(this.pollTimeoutId);
    }
  }

  send(): void {
    const content = this.draft.trim();
    if (!content || this.isWaiting || !this.conversationId) {
      return;
    }

    this.messages.push({ role: 'user', content });
    this.draft = '';
    this.isWaiting = true;
    this.scrollToBottom();

    this.chatService.sendMessage(this.conversationId, content).subscribe({
      next: res => this.pollTask(res.task_id),
      error: () => this.finishWithError("Couldn't send that message. Please try again.")
    });
  }

  private pollTask(taskId: string): void {
    this.chatService.getTask(taskId).subscribe({
      next: task => {
        if (task.status === 'completed') {
          this.messages.push({ role: 'assistant', content: task.result?.content ?? '' });
          this.isWaiting = false;
          this.cdr.detectChanges();
          this.scrollToBottom();
        } else if (task.status === 'failed') {
          this.finishWithError(task.error ?? 'Something went wrong answering that.');
        } else {
          // still queued or processing — the local model runs on CPU here,
          // so a reply can genuinely take a minute or more.
          this.pollTimeoutId = setTimeout(() => this.pollTask(taskId), POLL_INTERVAL_MS);
        }
      },
      error: () => this.finishWithError("Lost track of that message's status. Please try again.")
    });
  }

  private finishWithError(message: string): void {
    this.messages.push({ role: 'error', content: message });
    this.isWaiting = false;
    this.cdr.detectChanges();
    this.scrollToBottom();
  }

  private scrollToBottom(): void {
    setTimeout(() => this.scrollAnchor?.nativeElement.scrollIntoView({ behavior: 'smooth' }), 0);
  }
}
