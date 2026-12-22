package com.jobsanthai.repository;

import com.jobsanthai.entity.ChatSession;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.Optional;

public interface ChatSessionRepository extends JpaRepository<ChatSession, Long> {
    Optional<ChatSession> findTopByUserIdOrderByCreatedAtDesc(Long userId);
}
