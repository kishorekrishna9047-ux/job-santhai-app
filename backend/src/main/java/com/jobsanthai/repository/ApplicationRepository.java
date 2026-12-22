package com.jobsanthai.repository;

import com.jobsanthai.entity.Application;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface ApplicationRepository extends JpaRepository<Application, Long> {
    boolean existsByUserIdAndJobId(Long userId, Long jobId);
    List<Application> findByUserId(Long userId);
}
